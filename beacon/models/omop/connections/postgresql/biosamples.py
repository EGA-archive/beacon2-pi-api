import logging
from typing import Optional
from sqlalchemy import select, func, bindparam, distinct, cast, String, and_, or_, text

from beacon.models.omop.connections.postgresql.utilities import RequestParams, DefaultSchemas, basic_query, peek, search_ontologies_bio, MAX_LIMIT
import beacon.models.omop.connections.postgresql.mappings as mappings
from beacon.connections.postgresql_omop.__init__ import client
from beacon.connections.postgresql_omop import get_table
from beacon.models.omop.connections.postgresql.individuals import ind_base, iso, format_query
from beacon.connections.mongo.client import get_client as get_mongo_client
from beacon.connections.postgresql_omop.client import get_client as get_postgres_client

LOG = logging.getLogger(__name__)

def map_domains(domain_id):
    # Domain_id : Table in OMOP
    dictMapping = {
        'Specimen': 'specimen_concept_id',
        'Spec Anatomic Site':'"anatomic_site_concept_id"'
    }
    return dictMapping[domain_id]

async def search_descendants(concept_id):
    vocab_conc_anc = get_table("concept_ancestor", schema="vocabularies")
    records = select(
        vocab_conc_anc.c.descendant_concept_id
    ).where(
        vocab_conc_anc.c.ancestor_concept_id == bindparam("concept_id"))
    async with client.connect() as conn:
        records = await conn.execute(records, {"concept_id": concept_id})
    l_descendants = set()
    for descendant in records:
        l_descendants.add(descendant[0])
        
    return l_descendants

def create_dynamic_filter(filters):
    list_person = []
    for fltr in filters:
        # Default type of filter is ontology
        filterType = 'Ontology'
        # For now there is no Alphanumeric available option
        if fltr[2]:       # If filter has an operator (operator!=None) it is an Alphanumeric filter
            filterType = 'Alphanumeric'
        if ("specimen_concept_id" in fltr[0] or "anatomic_site_concept_id" in fltr[0]):
            variable_name = fltr[0]
            or_block = or_(
                *(text(f"{variable_name} = {concept_id}") for concept_id in fltr[1])
            )
            list_person.append(or_block)

    return list_person

def super_query_count(filters):
    cdm_specimen = get_table("specimen", schema="cdm")
    if not filters:
        where_clause = [True]
    elif isinstance(filters, list):
        where_clause = filters
    else:
        where_clause = [filters]
    query = select(
        func.count(distinct(cdm_specimen.c.specimen_id))
    ).where(
        and_(*where_clause)
    ) 

    return query

def super_query_get(filters, offset, limit):
    cdm_specimen = get_table("specimen", schema="cdm")
    if not filters:
        where_clause = [True]
    elif isinstance(filters, list):
        where_clause = filters
    else:
        where_clause = [filters]
    query = (
        select(cdm_specimen.c.specimen_id)
        .where(and_(*where_clause))
        .limit(limit).offset(offset)
    )

    return query

async def checkFilters(filtersDict, offset, limit, typeQuery):
    vocab_conc = get_table("concept", schema="vocabularies")
    listOfList = []
    dictTableMap = []
    for filt in filtersDict:
        listConcept_id = set()
        operator = None
        value = None
        includeDescendantTerms = True
        typeFilter = 'Ontology'
        # Check query
        # Parse query depend on POST/GET query
        if typeQuery == 'POST':
            if 'includeDescendantTerms' in filt:
                if filt['includeDescendantTerms'] == False:
                    includeDescendantTerms = False
            if 'operator' in filt:
                typeFilter = 'Alphanumeric'
                operator = filt['operator']
                value = filt['value']
                includeDescendantTerms = False
            if 'id' in filt:
                filterId = filt['id']
            else:
                return [], 0
        else: # If GET
            filterId = filt
        if typeFilter == "Ontology" or typeFilter == "Alphanumeric":
            if "OMOP" in filterId:
                vocabulary_id, concept_code = filterId.split(':')
                concept_id = int(concept_code)
                records = select(
                    vocab_conc.c.concept_id, vocab_conc.c.domain_id
                ).where(
                    (vocab_conc.c.concept_id == concept_id)
                ) 
                async with client.connect() as conn:
                    result = await conn.execute(records, {"vocabulary_id": vocabulary_id, "concept_code": concept_code})
                    rows = result.mappings().all()
            else:
                vocabulary_id, concept_code = filterId.split(':')
                clean_concept = vocab_conc.c.concept_code
                clean_vocab = vocab_conc.c.vocabulary_id
                records = select(
                    vocab_conc.c.concept_id, vocab_conc.c.domain_id
                ).where(
                    (clean_vocab == vocabulary_id) & (clean_concept == concept_code)
                )
                async with client.connect() as conn:
                    records = await conn.execute(records, {"vocabulary_id": vocabulary_id, "concept_code": concept_code})
                    records = records.mappings().all() 
            # Check if records is empty
            res = peek(records)      
            if res is None:
                return [], 0
            __, records = res
            for record in records:
                original_concept_id = record["concept_id"]
                domain_id = record["domain_id"]
                listConcept_id.add(original_concept_id)
                # Look in which domains the concept_id belongs
                tableMap=map_domains(domain_id)
                if includeDescendantTerms:
                    # Import descendants of the concept_id
                    concept_ids= await search_descendants(original_concept_id)
                    # Concept_id and descendants in same set()
                    listConcept_id = listConcept_id.union(concept_ids)
            dictTableMap.append([tableMap, listConcept_id, operator, value])

    base_filter = create_dynamic_filter(dictTableMap)
    query_count = super_query_count(base_filter)
    count_records = await basic_query(query_count)
    query_get = super_query_get(base_filter, offset, limit)
    records_get = await basic_query(query_get)
    listOfList = [record["specimen_id"] for record in records_get]

    return listOfList, count_records[0]["count_1"]

async def filters_bio(filtersDict, offset, limit):
    if type(filtersDict[0]) is dict:         # If filter is from Post
        listFilters, count = await checkFilters(filtersDict, offset, limit, 'POST')
    else:
        listFilters, count = await checkFilters(filtersDict, offset, limit, 'GET')

    return listFilters, count

#####

def format_query_bio(biosamples):
    list_format = []
    for sample in biosamples:
        dict_biosample =  { 
            "id": str(sample.get("specimen_id", "")),
            "individualId": str(sample.get("person_id", "")),
            "biosampleStatus": {
                "id": sample["disease_status_concept_id"]["id"],
                "label": sample["disease_status_concept_id"]["label"]
            },
            "sampleOriginType": {
                "id" : sample["anatomic_site_concept_id"]["id"],
                "label" : sample["anatomic_site_concept_id"]["label"]
            },
            "collectionMoment": sample.get("specimen_date", ""),
            "collectionDate": sample.get("specimen_datetime", ""),
            "info": {}
            }
        list_format.append(dict_biosample)
        
    return list_format

async def apply_omop_filters_bio(qparams, entry_id):
    if qparams.query.pagination.limit == 0:
        qparams.query.pagination.limit = MAX_LIMIT

    if not qparams.query.pagination.limit:
        qparams.query.pagination.limit = 10

    if qparams.query.filters:
        listIds, count_ids = await filters_bio(
            qparams.query.filters,
            offset=qparams.query.pagination.skip,
            limit=None
        )

        entry_id = list(set(entry_id) & set(listIds))

    return entry_id

###

async def get_biosamples(entry_id: Optional[str] = None, qparams: RequestParams = RequestParams()):
    cdm_specimen = get_table("specimen", schema="cdm")
    def normalize_ids(entry_id):
        if entry_id is None:
            return None
        if isinstance(entry_id, list):
            return [int(x) for x in entry_id]
        return [int(entry_id)]
    entry_id = normalize_ids(entry_id)
    orig_entry_id = entry_id

    if qparams.query.pagination.limit == 0:
        qparams.query.pagination.limit = MAX_LIMIT
    if not qparams.query.pagination.limit:
        qparams.query.pagination.limit = 10
    async with client.connect() as conn:
        if qparams.query.filters:
            listIds, count_ids = await filters_bio(qparams.query.filters,
                            offset=qparams.query.pagination.skip,
                            limit=qparams.query.pagination.limit)
            if count_ids == 0:
                return DefaultSchemas.BIOSAMPLES, count_ids, []
            entry_id = listIds
        else:
            if entry_id is None:
                default_query = select(cdm_specimen.c.specimen_id).limit(qparams.query.pagination.limit).offset(qparams.query.pagination.skip)
                result = await conn.execute(default_query)
                entry_id = result.scalars().all()
            elif not isinstance(entry_id, list):
                entry_id = [entry_id]
    
        specimen_ids = entry_id
        bio_samples = []
        
        spcmn_query = select(
            cdm_specimen.c.specimen_id,
            cdm_specimen.c.person_id, 
            cdm_specimen.c.disease_status_concept_id, 
            cdm_specimen.c.anatomic_site_concept_id, 
            cast(cdm_specimen.c.specimen_date, String), 
            cast(cdm_specimen.c.specimen_datetime, String)
        ).where(
            cdm_specimen.c.specimen_id.in_(specimen_ids))

        result = await conn.execute(spcmn_query, {"limit": qparams.query.pagination.limit, "offset": qparams.query.pagination.skip, "entry_id": entry_id})
        rows = result.mappings().all()
        for row in rows:
            bio_samples.append(dict(row))  

        if qparams.query.filters:
            counter = count_ids
        elif orig_entry_id is None:
            counter_query = select(func.count('*')).select_from(cdm_specimen)
            result = await conn.execute(counter_query) 
            counter = result.scalar_one()
        else:
            counter = len(bio_samples)

    docs = await search_ontologies_bio(bio_samples)
    docs = format_query_bio(docs)

    return DefaultSchemas.BIOSAMPLES, counter, docs

####

async def get_individuals_of_biosample(entry_id: Optional[str], qparams: RequestParams = RequestParams()):    
    cdm_specimen = get_table("specimen", schema="cdm")
    biosample_id = int(entry_id)

    async with client.connect() as conn:
        query = select(cdm_specimen.c.person_id).where(cdm_specimen.c.specimen_id == biosample_id)
        result = await conn.execute(query)
        person = result.scalar_one()

        docs = await ind_base(person, qparams=qparams)
        counter = len(docs)

    docs = format_query(docs)
    docs = iso(docs)
    
    return DefaultSchemas.INDIVIDUALS, counter, docs

####

async def get_cohort_of_biosample(entry_id: Optional[str], qparams: RequestParams = RequestParams()):
    from beacon.models.omop.connections.postgresql.cohorts import create_cohort_model
    cdm_cohort_def = get_table("cohort_definition", schema="cdm")
    cdm_cohort = get_table("cohort", schema="cdm")
    cdm_specimen = get_table("specimen", schema="cdm")
    biosample_id = int(entry_id)

    async with client.connect() as conn:
        query = select(cdm_specimen.c.person_id).where(cdm_specimen.c.specimen_id == biosample_id)
        result = await conn.execute(query)
        person_id = result.scalar_one()

        query = select(
            cdm_cohort.c.cohort_definition_id
        ).where(cdm_cohort.c.subject_id == person_id)
        result = await conn.execute(query)
        cohort_ids = [row["cohort_definition_id"] for row in result.mappings().all()]
        
        records_query = select(
            cdm_cohort_def.c.cohort_definition_id,
            cdm_cohort_def.c.cohort_definition_name,
            cast(cdm_cohort_def.c.cohort_initiation_date, String)
        ).where(cdm_cohort_def.c.cohort_definition_id.in_(cohort_ids))

        result = await conn.execute(records_query)
        records = result.mappings().all()

        docs = []
        for cohort in records:
            cohort_id = cohort["cohort_definition_id"]
            dict_cohort = {'id': str(cohort_id), 'date': cohort["cohort_initiation_date"], 'name': cohort["cohort_definition_name"]}
            stmt = select(cdm_cohort.c.subject_id).where(cdm_cohort.c.cohort_definition_id == cohort_id)
            result_individuals = await conn.execute(stmt)
            rows = result_individuals.mappings().all()
            individuals = [row["subject_id"] for row in rows]
            cohortBasicInfo = {'cohort': dict_cohort, 'individuals': individuals}
            cohort_model = await create_cohort_model(cohortBasicInfo)
            if cohort_model is not None:
                docs.append(cohort_model)

    count = len(records)

    return DefaultSchemas.COHORTS, count, docs


####

async def get_biosamples_of_analyses(entry_id: Optional[str] = None, qparams: RequestParams = RequestParams()):
    # Mongo
    mongo_client = get_mongo_client()
    analyses = mongo_client["beacon"].analyses

    analysis = analyses.find_one(
        {"id": entry_id},
        {"biosampleId": 1, "_id": 0}
    )

    if analysis is None:
        return DefaultSchemas.BIOSAMPLES, 0, []

    biosample_id = analysis["biosampleId"]
    biosample_id = int(biosample_id)

    # PostgreSQL
    postgres_client = get_postgres_client()
    cdm_specimen = get_table("specimen", schema="cdm")

    async with postgres_client.connect() as conn:
        records_query = select(
            cdm_specimen.c.specimen_id,
            cdm_specimen.c.person_id,
            cdm_specimen.c.disease_status_concept_id,
            cdm_specimen.c.anatomic_site_concept_id,
            cast(cdm_specimen.c.specimen_date, String),
            cast(cdm_specimen.c.specimen_datetime, String)
        ).where(
            cdm_specimen.c.specimen_id.in_(biosample_id)
        )

        result = await conn.execute(records_query)
        records = result.mappings().all()

    count = len(records)

    listValues = []
    for record in records:
        listValues.append({
            "specimen_id": record["specimen_id"],
            "person_id": record["person_id"],
            "disease_status_concept_id": record["disease_status_concept_id"],
            "anatomic_site_concept_id": record["anatomic_site_concept_id"],
            "specimen_date": record["specimen_date"],
            "specimen_datetime": record["specimen_datetime"]
        })

    docs = await search_ontologies_bio(listValues)
    docs = format_query_bio(docs)

    return DefaultSchemas.BIOSAMPLES, count, docs

####

async def get_biosamples_of_runs(entry_id: Optional[str] = None, qparams: RequestParams = RequestParams()):
    # Mongo
    mongo_client = get_mongo_client()
    runs = mongo_client["beacon"].runs

    runs = runs.find_one(
        {"id": entry_id},
        {"biosampleId": 1, "_id": 0}
    )

    if runs is None:
        return DefaultSchemas.BIOSAMPLES, 0, []

    biosample_id = runs["biosampleId"]
    biosample_id = int(biosample_id)

    # PostgreSQL
    postgres_client = get_postgres_client()
    cdm_specimen = get_table("specimen", schema="cdm")

    async with postgres_client.connect() as conn:
        records_query = select(
            cdm_specimen.c.specimen_id,
            cdm_specimen.c.person_id,
            cdm_specimen.c.disease_status_concept_id,
            cdm_specimen.c.anatomic_site_concept_id,
            cast(cdm_specimen.c.specimen_date, String),
            cast(cdm_specimen.c.specimen_datetime, String)
        ).where(
            cdm_specimen.c.specimen_id.in_(biosample_id)
        )

        result = await conn.execute(records_query)
        records = result.mappings().all()

    count = len(records)

    listValues = []
    for record in records:
        listValues.append({
            "specimen_id": record["specimen_id"],
            "person_id": record["person_id"],
            "disease_status_concept_id": record["disease_status_concept_id"],
            "anatomic_site_concept_id": record["anatomic_site_concept_id"],
            "specimen_date": record["specimen_date"],
            "specimen_datetime": record["specimen_datetime"]
        })

    docs = await search_ontologies_bio(listValues)
    docs = format_query_bio(docs)

    return DefaultSchemas.BIOSAMPLES, count, docs

####

async def get_biosamples_of_dataset(entry_id: Optional[str] = None, qparams: RequestParams = RequestParams()):
    # Mongo
    mongo_client = get_mongo_client()
    datasets = mongo_client["beacon"].datasets
    runs = mongo_client["beacon"].runs
    
    datasets = datasets.find_one(
        {"id": entry_id},
        {"id": 1, "_id": 0}
    )

    if datasets is None:
        return DefaultSchemas.INDIVIDUALS, 0, []

    dtst_id = datasets["id"]
    runs = runs.find_one(
        {"datasetId": dtst_id},
        {"biosampleId": 1, "_id": 0}
    )

    if runs is None:
        return DefaultSchemas.BIOSAMPLES, 0, []

    biosample_id = runs["biosampleId"]
    biosample_id = int(biosample_id)

    entry_ids = await apply_omop_filters_bio(qparams, biosample_id)

    # PostgreSQL
    postgres_client = get_postgres_client()
    cdm_specimen = get_table("specimen", schema="cdm")

    async with postgres_client.connect() as conn:
        records_query = select(
            cdm_specimen.c.specimen_id,
            cdm_specimen.c.person_id,
            cdm_specimen.c.disease_status_concept_id,
            cdm_specimen.c.anatomic_site_concept_id,
            cast(cdm_specimen.c.specimen_date, String),
            cast(cdm_specimen.c.specimen_datetime, String)
        ).where(
            cdm_specimen.c.specimen_id.in_(entry_ids)
        )

        result = await conn.execute(records_query)
        records = result.mappings().all()

    count = len(records)

    listValues = []
    for record in records:
        listValues.append({
            "specimen_id": record["specimen_id"],
            "person_id": record["person_id"],
            "disease_status_concept_id": record["disease_status_concept_id"],
            "anatomic_site_concept_id": record["anatomic_site_concept_id"],
            "specimen_date": record["specimen_date"],
            "specimen_datetime": record["specimen_datetime"]
        })

    docs = await search_ontologies_bio(listValues)
    docs = format_query_bio(docs)

    return DefaultSchemas.BIOSAMPLES, count, docs

####

async def get_biosamples_of_variant(entry_id: Optional[str] = None, qparams: RequestParams = RequestParams()):
    # Mongo
    mongo_client = get_mongo_client()
    genomic_variations = mongo_client["beacon"].genomicVariations
    targets_collection = mongo_client["beacon"].targets
    case_level_data = mongo_client["beacon"].caseLevelData

    # Find the genomic variant using its Mongo _id
    variant = genomic_variations.find_one(
        {"_id": entry_id},
        {"identifiers.genomicHGVSId": 1, "datasetId": 1, "_id": 0}
    )

    if variant is None:
        return DefaultSchemas.INDIVIDUALS, 0, []

    hgvs_id = variant["identifiers"]["genomicHGVSId"]
    dataset_id = variant["datasetId"]

    # Retrieve genotype information
    case_data = case_level_data.find_one({
        "datasetId": dataset_id,
        "id": hgvs_id
    })

    if case_data is None:
        return DefaultSchemas.INDIVIDUALS, 0, []

    # Retrieve the positional relationship with biosamples
    targets = targets_collection.find_one(
        {"datasetId": dataset_id},
        {"biosampleIds": 1, "_id": 0}
    )

    if targets is None:
        return DefaultSchemas.INDIVIDUALS, 0, []

    list_of_targets = targets["biosampleIds"]

    # Apply zygosity filters
    biosampleIds=[]
    biosampleIds_restricted=[]
    filters=qparams.query.filters
    new_filters=[]
    if filters != []: # If there are filters, check if there are zygosity filters.
        for filter in filters:
            if filter['id']=='GENO:0000458': # If there is any filter of homozygosity, collect only those ids.
                for key, value in case_data.items():
                    if key != 'datasetId' and key != 'id' and key != '_id' and value != '11':
                        biosampleIds_restricted.append(list_of_targets[int(key)])
                filters.remove(filter)
            elif filter['id']=='GENO:0000136': # If there is any filter of heterozygosity, collect only those ids.
                for key, value in case_data.items():
                    if key != 'datasetId' and key != 'id' and key != '_id' and value != '10' and value != '01' and value != 'y':
                        biosampleIds_restricted.append(list_of_targets[int(key)])
                filters.remove(filter)
            else: # Otherwise, collect all the ids.
                new_filters.append(filter)
                for key, value in case_data.items():
                    if key != 'datasetId' and key != 'id' and key != '_id':
                        biosampleIds.append(list_of_targets[int(key)])
    else: # Otherwise, collect all the ids.
        for key, value in case_data.items():
            if key != 'datasetId' and key != 'id' and key != '_id':
                biosampleIds.append(list_of_targets[int(key)])
    # Check if there are any ids that need to be removed because of the zygosity.
    if biosampleIds_restricted != [] and biosampleIds != []:
        for biosampleId in biosampleIds:
            if biosampleId not in biosampleIds_restricted:
                biosampleIds.remove(biosampleId)
    elif biosampleIds_restricted != [] and biosampleIds == []:
        biosampleIds = biosampleIds_restricted

    biosample_ids = list(set(biosampleIds))
    biosample_ids = [int(biosample_id) for biosample_id in biosample_ids]

    # PostgreSQL
    postgres_client = get_postgres_client()
    cdm_specimen = get_table("specimen", schema="cdm")

    async with postgres_client.connect() as conn:
        entry_ids = await apply_omop_filters_bio(qparams, biosample_ids)

        records_query = select(
            cdm_specimen.c.specimen_id,
            cdm_specimen.c.person_id,
            cdm_specimen.c.disease_status_concept_id,
            cdm_specimen.c.anatomic_site_concept_id,
            cast(cdm_specimen.c.specimen_date, String),
            cast(cdm_specimen.c.specimen_datetime, String)
        ).where(
            cdm_specimen.c.specimen_id.in_(entry_ids))

        result = await conn.execute(records_query)
        records = result.mappings().all()

    count = len(records)

    listValues = []
    for record in records:
        listValues.append({
            "specimen_id": record["specimen_id"],
            "person_id": record["person_id"],
            "disease_status_concept_id": record["disease_status_concept_id"],
            "anatomic_site_concept_id": record["anatomic_site_concept_id"],
            "specimen_date": record["specimen_date"],
            "specimen_datetime": record["specimen_datetime"]
        })

    docs = await search_ontologies_bio(listValues)
    docs = format_query_bio(docs)

    return DefaultSchemas.BIOSAMPLES, count, docs