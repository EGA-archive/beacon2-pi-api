from beacon.logs.logs import log_with_args_mongo
from beacon.conf.conf_override import config
from beacon.connections.mongo.utils import get_count, get_documents, query_id, get_documents_for_cohorts, query_variantInternalId
from beacon.models.ga4gh.beacon_v2_default_model.connections.mongo.utils import get_phenotypic_cross_query_attributes
from beacon.connections.mongo.filters.filters import apply_filters
from beacon.models.ga4gh.beacon_v2_default_model.connections.mongo.filters.request_parameters.apply_request_parameters import apply_request_parameters
from beacon.connections.mongo import conf as mongo_conf
from beacon.connections.mongo.client import get_client
from beacon.response.classes import CollectionsResponse
from beacon.auditing.decorators.audit_event import audit_event
from beacon.auditing.decorators.audit_database import audit_database

@audit_database
@audit_event('database_operation')
@log_with_args_mongo(config.level)
def get_datasets(self):
    client=get_client()
    datasets=client[mongo_conf.database_name].datasets
    # Find all the datasets in the mongo database.
    query = {}
    query = datasets.find(query)
    return query

@audit_database
@audit_event('database_operation')
@log_with_args_mongo(config.level)
def get_full_datasets(self):
    client=get_client()
    datasets=client[mongo_conf.database_name].datasets
    # Create the query syntax depending on it there is any entry id queried.
    if self.request_attributes.entry_id == None:
        query = {}
    else:
        query = {'id': self.request_attributes.entry_id}
    query = apply_filters(self, {}, self.request_attributes.qparams.query.filters, {}, None)
    query = datasets.find(query, {"_id": 0})
    try:
        # Collect all the datasets found with the query performed.
        if self.request_attributes.qparams.query.requestParameters["datasets"] != []: # If there are datasets requested, then, query just for those datasets.
            response_converted = (
                [r for r in query if r["id"] in self.request_attributes.qparams.query.requestParameters["datasets"]] if query else []
            )
        else:
            response_converted = (
                [r for r in query] if query else []
            ) 
    except Exception:
        response_converted = (
            [r for r in query] if query else []
        )
    # Count how many datasets are to be returned in response.
    count = len(response_converted)
    return CollectionsResponse(docs=response_converted, count=count)

@audit_database
@log_with_args_mongo(config.level)
def get_list_of_datasets(self):
    # Get all the datasets to be returned in response and put them in a list.
    datasets = get_datasets(self)
    beacon_datasets = [ r for r in datasets ]
    return beacon_datasets

@audit_database
@log_with_args_mongo(config.level)
def get_dataset_with_id(self):
    client=get_client()
    datasets=client[mongo_conf.database_name].datasets
    limit = self.request_attributes.qparams.query.pagination.limit
    # Handle the request parameters and create the first built of the query.
    query_parameters, parameters_as_filters = apply_request_parameters(self, {}, self.request_attributes.entry_id)
    if parameters_as_filters == True:
        query, parameters_as_filters = apply_request_parameters(self, {}, self.request_attributes.entry_id)
    else:
        query={}
    # Include the id queried in the query.
    query = query_id(self, query, self.request_attributes.entry_id)
    # Count all the datasets to be returned in response.
    count = get_count(self, datasets, query)
    # Find the datasets to be returned in response.
    docs = get_documents(self,
        datasets,
        query,
        self.request_attributes.qparams.query.pagination.skip,
        self.request_attributes.qparams.query.pagination.skip*limit
    )
    response_converted = (
                [r for r in docs] if docs else []
            )
    return CollectionsResponse(docs=response_converted, count=count)

@audit_database
@log_with_args_mongo(config.level)
def get_cohorts(self):
    client=get_client()
    cohorts=client[mongo_conf.database_name].cohorts
    limit = self.request_attributes.qparams.query.pagination.limit
    # Process filters
    query = apply_filters(self, {}, self.request_attributes.qparams.query.filters, {}, None)
    # Collect all the datasets found with the query performed.
    try:
        if self.request_attributes.qparams.query.requestParameters["datasets"] != None:# If there are datasets requested, then, query just for those datasets.
            try:
                query["$and"].append({"datasetId": {"$in": self.request_attributes.qparams.query.requestParameters["datasets"]}})
            except Exception:
                query["$and"]=[]
                query["$and"].append({"datasetId": {"$in": self.request_attributes.qparams.query.requestParameters["datasets"]}})
    except Exception:
        pass
    # Count all the cohorts to be returned in response.
    count = get_count(self, cohorts, query)
    # Find the cohorts to be returned in response.
    docs = get_documents(self,
        cohorts,
        query,
        self.request_attributes.qparams.query.pagination.skip,
        self.request_attributes.qparams.query.pagination.skip*limit
    )
    response_converted = (
        [r for r in docs] if docs else []
    )
    return CollectionsResponse(docs=response_converted, count=count)

@audit_database
@log_with_args_mongo(config.level)
def get_cohort_with_id(self):
    client=get_client()
    cohorts=client[mongo_conf.database_name].cohorts
    limit = self.request_attributes.qparams.query.pagination.limit
    # Process filters
    query = apply_filters(self, {}, self.request_attributes.qparams.query.filters, {}, "a")
    # Include the id queried in the query.
    query = query_id(self, query, self.request_attributes.entry_id)
    # Count all the cohorts to be returned in response.
    count = get_count(self, cohorts, query)
    # Find the datasets to be returned in response.
    docs = get_documents(self,
        cohorts,
        query,
        self.request_attributes.qparams.query.pagination.skip,
        self.request_attributes.qparams.query.pagination.skip*limit
    )
    response_converted = (
        [r for r in docs] if docs else []
    )
    return CollectionsResponse(docs=response_converted, count=count)

@audit_database
@log_with_args_mongo(config.level)
def get_cross_collections(self):
    client=get_client()
    genomicVariations=client[mongo_conf.database_name].genomicVariations
    limit = self.request_attributes.qparams.query.pagination.limit
    # Process filters
    query = apply_filters(self, {}, self.request_attributes.qparams.query.filters, {}, "a")

    # Translate the ids that relate the two collection record types and get the records.
    mapping = get_phenotypic_cross_query_attributes(self, self.request_attributes.entry_type, self.request_attributes.pre_entry_type)
    if mapping["secondary_collection"] == genomicVariations:
        query = query_variantInternalId(self, query, self.request_attributes.entry_id)
    else:
        # Include the id queried in the query.
        query = query_id(self, query, self.request_attributes.entry_id)

    docs = get_documents_for_cohorts(self,
        mapping["secondary_collection"],
        query,
        0,
        0
    )

    final_query = {mapping["idq"]: {"$in": [doc[mapping["idq2"]] for doc in docs]}}
    docs = get_documents(self,
        self.request_attributes.mongo_collection,
        final_query,
        self.request_attributes.qparams.query.pagination.skip,
        self.request_attributes.qparams.query.pagination.skip*limit
    )
    # Count all the records to be returned in response.
    count = get_count(self, self.request_attributes.mongo_collection, final_query)
    response_converted = (
        [r for r in docs] if docs else []
    )
    return CollectionsResponse(docs=response_converted, count=count)
