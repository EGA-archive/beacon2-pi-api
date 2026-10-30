
from aiohttp.web_request import Request
from aiohttp import web
from beacon.request.parameters import RequestParams
import logging
from beacon.logs.logs import log_with_args
from beacon.conf.conf_override import config
from beacon.exceptions.exceptions import IncoherenceInRequestError, InvalidRequest, WrongURIPath, NoFiltersAllowed
import html
from beacon.conf import filtering_terms
from beacon.connections.mongo import conf as mongo_conf
import os
from beacon.request.parameters import RequestMeta, SchemasPerEntity
from pydantic import ValidationError
from beacon.utils.modules import get_one_module_conf, load_source_module, get_endpoint_lookup_override

@log_with_args(config.level)
def parse_query_string(self, request):
    '''
    Here we process the query string dictionary, which comes in a multidict (request.query) with each of the parameters as key of the dict and we transform it in a dictionary
    that validates against a beacon v2 json body request.
    '''
    query_string_body={}
    query_string_body["query"]={}
    query_string_body["query"]["requestParameters"]={}
    query_string_body["meta"]={}
    for k, v in request.query.items():
        v = html.escape(v)
        if k == 'filters':
            v_list=[]
            if ',' in v:
                v_list =v.split(',')
            else:
                v_list.append(v)
            query_string_body["query"]["filters"]=[]
            is_or = False
            or_list=[]
            for id in v_list:
                v_dict={}
                new_id=id
                if '&gt;' in new_id:
                    split_id = new_id.split('&gt;')
                    v_dict["id"]=split_id[0]
                    new_id=split_id[0]
                    v_dict["operator"]='>'
                    v_dict["value"]=split_id[1]
                elif '&lt;' in new_id:
                    split_id = new_id.split('&lt;')
                    v_dict["id"]=split_id[0]
                    new_id=split_id[0]
                    v_dict["operator"]='<'
                    v_dict["value"]=split_id[1]
                elif '=' in new_id:
                    split_id = new_id.split('=')
                    v_dict["id"]=split_id[0]
                    new_id=split_id[0]
                    v_dict["operator"]='='
                    v_dict["value"]=split_id[1]
                elif '!' in new_id:
                    split_id = new_id.split('!')
                    v_dict["id"]=split_id[0]
                    new_id=split_id[0]
                    v_dict["operator"]='!'
                    v_dict["value"]=split_id[1]
                if '[' and ']' in new_id:
                    new_id = new_id.replace('[','')
                    new_id = new_id.replace(']','')
                    v_dict['id'] = new_id
                    is_or=False
                elif '[' in new_id:
                    v_dict['id'] = new_id.replace('[','')
                    is_or=True
                elif ']' in new_id:
                    v_dict['id'] = new_id.replace(']','')
                    is_or=False
                else:
                    v_dict['id']=new_id
                if is_or == True:
                    or_list.append(v_dict)
                elif is_or == False and or_list != []:
                    or_list.append(v_dict)
                    query_string_body["query"]["filters"].append(or_list)
                    or_list = []
                elif is_or == False:
                    query_string_body["query"]["filters"].append(v_dict)
        elif k == 'includeResultsetResponses':
            query_string_body["query"]["includeResultsetResponses"] = v
        elif k == 'skip':
            try:
                query_string_body["query"]["pagination"]["skip"] = v
            except Exception:
                query_string_body["query"]["pagination"]= {}
                query_string_body["query"]["pagination"]["skip"] = v
        elif k == 'limit':
            try:
                query_string_body["query"]["pagination"]["limit"] = v
            except Exception:
                query_string_body["query"]["pagination"]= {}
                query_string_body["query"]["pagination"]["limit"] = v
        elif k == 'testMode':
            query_string_body["query"]["testMode"] = v
        elif k == 'requestedSchemas':
            query_string_body["meta"]["requestedSchemas"] = [{"schema": v}]
        elif k == 'requestedGranularity':
            query_string_body["query"]["requestedGranularity"] = v
        elif k == 'datasets':
            query_string_body["query"]["requestParameters"][k]=[v]
        elif k in ["start", "end"]:
            if ',' in v:
                v_splitted = v.split(',')
                query_string_body["query"]["requestParameters"][k]=[int(v) for v in v_splitted]
            else:
                query_string_body["query"]["requestParameters"][k]=[int(v)]
        else:
            query_string_body["query"]["requestParameters"][k]=v
    if query_string_body["query"]["requestParameters"]=={}:
        query_string_body["query"].pop("requestParameters")
    if query_string_body["meta"]=={}:
        query_string_body.pop("meta")
    if query_string_body["query"]=={}:
        query_string_body.pop("query")
    return query_string_body

@log_with_args(config.level)
async def get_qparams(self, request):
    '''
    The function will catch all the parameters in the query string and see if they also exist in a json body of the request. If a parameter is found in both places and is different, we
    will return a Bad Request. After that, the params request will be validated against a pydantic class RequestParams and an instance of the object class will be 
    returned to have a variable called qparams with the query parameters that will be used for processing the query.
    '''
    try:
        query_string_body=parse_query_string(self, request)
        post_data = await request.json() if request.has_body else {}
        final_body=post_data
        for k, v in query_string_body.items():
            if post_data.get(k) == None:
                final_body[k]=v
            else:
                for k1, v1 in v.items():
                    if isinstance(v1, dict):
                        for k2, v2 in v1.items():
                            if post_data[k][k1].get(k2)==None:
                                final_body[k][k1][k2]=v2
                            elif post_data[k][k1][k2]!=v2:
                                raise IncoherenceInRequestError('two parameters conflict from string: {} and from json body query: {}'.format(v1, post_data[k][k1][k2]))
                    elif isinstance(v1, list):
                        for item in v1:
                            if item not in post_data[k][k1]:
                                final_body[k][k1].append(item)
                    elif post_data[k][k1]!=v1:
                        raise IncoherenceInRequestError('two parameters conflict from string: {} and from json body query: {}'.format(v1, post_data[k][k1]))
        qparams = RequestParams(**final_body).from_request(final_body)
        self.request_attributes.qparams = qparams
    except ValidationError:
        raise InvalidRequest('set of meta/query parameters: {} not allowed'.format(post_data))
    
@log_with_args(config.level)
def set_entry_type_configuration(self):
    '''
    On the action of checking if there is a match between the endpoint queried an entry type in configuration, we then grab the database (source), max_granularity (allowed_granularity)
    and id name of the records of the entry type to keep them in the self.request_attributes object for later.
    '''
    if self.request_attributes.entry_type == 'filtering_terms':
        self.request_attributes.source = filtering_terms.database
        self.request_attributes.allowed_granularity = 'record'
    elif self.request_attributes.entry_type == 'map':
        self.request_attributes.allowed_granularity = 'record'
    elif self.request_attributes.entry_type == 'configuration':
        self.request_attributes.allowed_granularity = 'record'
    elif self.request_attributes.entry_type == 'info':
        self.request_attributes.allowed_granularity = 'record'
    elif self.request_attributes.entry_type == 'service-info':
        self.request_attributes.allowed_granularity = 'record'
    elif self.request_attributes.entry_type == 'entry_types':
        self.request_attributes.allowed_granularity = 'record'
    else:
        endpoint_module = get_one_module_conf(self.request_attributes.entry_type)
        for entry_typeid, params in endpoint_module.items():
            self.request_attributes.entry_type_id = entry_typeid
            for param_key, param_value in params.items():
                if param_key == 'max_granularity':
                    self.request_attributes.allowed_granularity = param_value
                elif param_key == 'connection':
                    self.request_attributes.source = param_value["name"]
                    if self.request_attributes.entry_type not in ['filtering_terms', 'map', 'configuration', 'info', 'service-info', 'entry_types']:
                        client_module=load_source_module(self, 'client')
                        client_function_from_module = getattr(client_module, 'get_client')
                        client = client_function_from_module()
                        self.request_attributes.client = client
                        self.request_attributes.table = param_value["table"]
                        if self.request_attributes.source == 'mongo':
                            connection = client[mongo_conf.database_name][self.request_attributes.table]
                            self.request_attributes.mongo_collection = connection
                    if self.request_attributes.entry_id != None:
                        if self.request_attributes.pre_entry_type == None:
                            self.request_attributes.function = param_value["functions"]["id_query_function_name_assigned"]
                        else:
                            lookup_override = get_endpoint_lookup_override(self.request_attributes.pre_entry_type, self.request_attributes.entry_type)
                            if lookup_override is not None:
                                lookup_connection = lookup_override["connection"]
                                self.request_attributes.source = lookup_connection["name"]
                                self.request_attributes.function = lookup_connection["functions"]["function_name_assigned"]
                            else:
                                pre_endpoint_module = get_one_module_conf(self.request_attributes.pre_entry_type)
                                for pre_entry_typeid, preparams in pre_endpoint_module.items():
                                    for pre_param_key, pre_param_value in preparams.items():
                                        if pre_param_key == 'lookups' and self.request_attributes.pre_entry_type != None:
                                            for lookup_param_entry_id, lookup_param_value in pre_param_value.items():
                                                endpoint_splitted = lookup_param_value["endpoint_name"].split('/')
                                                if endpoint_splitted[0] == self.request_attributes.pre_entry_type and endpoint_splitted[2] == self.request_attributes.entry_type:
                                                    #self.request_attributes.function = lookup_param_value["connection"]["functions"]["function_name_assigned"]
                                                    lookup_connection = lookup_param_value["connection"]
                                                    self.request_attributes.source = lookup_connection["name"]
                                                    self.request_attributes.function = lookup_connection["functions"]["function_name_assigned"]
                    else:
                        self.request_attributes.function = param_value["functions"]["function_name_assigned"]
                elif param_key == 'allow_queries_without_filters':
                    if self.request_attributes.entry_type not in ['filtering_terms', 'map', 'configuration', 'info', 'service-info', 'entry_types']:
                            if param_value == False and self.request_attributes.qparams.query.filters == [] and self.request_attributes.qparams.query.requestParameters == {}:
                                raise NoFiltersAllowed("{} endpoint doesn't allow query without filters".format(self.request_attributes.entry_type))
                elif param_key == 'schema':
                    if self.request_attributes.qparams.meta.requestedSchemas != []:
                        for schema in self.request_attributes.qparams.meta.requestedSchemas:
                            if schema["schema"] == param_value["default_schema_id"]:
                                self.request_attributes.returned_schema = [SchemasPerEntity(entityType=entry_typeid,schema=schema["schema"]).model_dump()]
                            elif schema["schema"] in param_value["supported_schemas"]:
                                self.request_attributes.returned_schema = [SchemasPerEntity(entityType=entry_typeid,schema=schema["schema"]).model_dump()]
                            else:
                                self.request_attributes.returned_schema = [SchemasPerEntity(entityType=entry_typeid,schema=param_value["default_schema_id"]).model_dump()]
                    elif self.request_attributes.entry_type not in ['filtering_terms', 'map', 'configuration', 'info', 'service-info', 'entry_types']:
                        self.request_attributes.returned_schema = [SchemasPerEntity(entityType=entry_typeid,schema=param_value["default_schema_id"]).model_dump()]



        
    
@log_with_args(config.level)
def set_entry_type(self, request):
    '''
    We receive an absolute url with a host and a port, the endpoint queried and the query string. We check that the url and host match with the beacon uri in conf and then
    we keep the name of the endpoint checking if it matches an entry type in configuration and the internal id queried, if there is one.
    '''
    abs_url_with_query_string=str(request.url)
    abs_url=abs_url_with_query_string.split('?')
    abs_url=abs_url[0]
    starting_endpoint = len(config.uri) + len(config.uri_subpath)
    new_starting_endpoints = []
    def_uri = config.uri + config.uri_subpath
    if 'https' not in abs_url and 'https' in def_uri:
        abs_url = abs_url.replace('http', 'https')
    used_uri=None
    if abs_url[:starting_endpoint] != def_uri :
        self.LOG.warning('configuration variable uri: {} not the same as where the beacon is hosted'.format(config.uri))
        for alternative_uri in config.allowed_uris:
            if alternative_uri == '*':
                used_uri='*'
                break
            new_starting_endpoint=len(alternative_uri)
            new_starting_endpoints.append(new_starting_endpoint)
            if abs_url[:new_starting_endpoint] != alternative_uri:
                self.LOG.warning('configuration variable allowed uri: {} not the same as where the beacon is hosted'.format(alternative_uri))
            else:
                used_uri=alternative_uri
                starting_endpoint=new_starting_endpoint
    else:
        used_uri = def_uri
    if used_uri is None:
        raise WrongURIPath('the {} parameter from conf.py is not the same as the root one received in request: {}. Configure you uri accordingly.'.format(config.uri, abs_url))
    if abs_url_with_query_string.endswith('/api'):
        self.request_attributes.entry_type='info'
        set_entry_type_configuration(self)
    else:
        if used_uri != '*':
            path_list = abs_url[starting_endpoint:].split('/')
            path_list = list(filter(None, path_list))
        else:
            used_uri_splitted = abs_url.split('/')
            if '.' not in used_uri_splitted[-3] and '/'+used_uri_splitted[-3] != config.uri_subpath:
                path_list=used_uri_splitted[-3:]
            elif '.' not in used_uri_splitted[-3]:
                path_list=used_uri_splitted[-2:]
            else:
                path_list=[used_uri_splitted[-1]]
        if path_list == []:
            raise WrongURIPath('the {} parameter from conf.py is not the same as the root one received in request: {}. Configure you uri accordingly.'.format(config.uri, abs_url))
        if len(path_list) > 2:
            try:
                self.request_attributes.pre_entry_type=path_list[0]
                self.request_attributes.entry_type=path_list[2]
            except Exception:
                raise WrongURIPath('path received is wrong, check your uri: {} from conf file to make sure is correct'.format(config.uri))
            self.request_attributes.entry_id=request.match_info.get('id', None)
            set_entry_type_configuration(self)
            
        else:
            try:
                self.request_attributes.entry_type=path_list[0]
            except Exception:
                raise WrongURIPath('path received is wrong, check your uri: {} from conf file to make sure is correct'.format(config.uri))
            self.request_attributes.entry_id=request.match_info.get('id', None)
            set_entry_type_configuration(self)
            

@log_with_args(config.level)
def set_response_type(self):
    '''
    We receive an absolute url with a host and a port, the endpoint queried and the query string. We check that the url and host match with the beacon uri in conf and then
    we keep the name of the endpoint checking if it matches an entry type in configuration and the internal id queried, if there is one.
    '''
    if self.request_attributes.qparams.query.includeResultsetResponses != 'NONE':
        self.request_attributes.response_type = 'resultSet'
    elif self.request_attributes.qparams.query.includeResultsetResponses == 'NONE' and self.request_attributes.allowed_granularity in ['count','record'] and self.request_attributes.qparams.query.requestedGranularity in ['count', 'record']:
        self.request_attributes.response_type = 'count'
    else:
        self.request_attributes.response_type = 'boolean'
    if self.request_attributes.allowed_granularity == 'boolean':
        self.request_attributes.returned_granularity = 'boolean'
    elif self.request_attributes.allowed_granularity in ['count', 'record'] and self.request_attributes.qparams.query.requestedGranularity == 'boolean':
        self.request_attributes.returned_granularity = 'boolean'
    elif self.request_attributes.allowed_granularity == 'record' and self.request_attributes.qparams.query.requestedGranularity == 'record' and self.request_attributes.response_type == 'resultSet':
        self.request_attributes.returned_granularity = 'record'
    else:
        self.request_attributes.returned_granularity = 'count'
    if self.request_attributes.qparams.meta.apiVersion in os.listdir("/beacon/framework"):
        self.request_attributes.returned_apiVersion = self.request_attributes.qparams.meta.apiVersion
    else:
        self.request_attributes.returned_apiVersion = config.api_version

    if self.request_attributes.entry_type == 'filtering_terms':
        self.request_attributes.returned_schema = {"schema": "filtering_terms-{}".format(self.request_attributes.returned_apiVersion)}
    elif self.request_attributes.entry_type == 'map':
        self.request_attributes.returned_schema = {"schema": "map-{}".format(self.request_attributes.returned_apiVersion)}
    elif self.request_attributes.entry_type == 'configuration':
        self.request_attributes.returned_schema = {"schema": "configuration-{}".format(self.request_attributes.returned_apiVersion)}
    elif self.request_attributes.entry_type == 'info':
        self.request_attributes.returned_schema = {"schema": "info-{}".format(self.request_attributes.returned_apiVersion)}
    elif self.request_attributes.entry_type == 'service-info':
        self.request_attributes.returned_schema = {"schema": "service-info-{}".format(self.request_attributes.returned_apiVersion)}
    elif self.request_attributes.entry_type == 'entry_types':
        self.request_attributes.returned_schema = {"schema": "entry_types-{}".format(self.request_attributes.returned_apiVersion)}

@log_with_args(config.level)
def set_ip(self, request):
    self.request_attributes.ip=request.remote

@log_with_args(config.level)
def set_headers(self, request):
    self.request_attributes.headers=request.headers

@log_with_args(config.level)
async def deconstruct_request(self, request):
    '''
    Here we grab the attributes that come from a request: ip, headers, entry_type related attributes and request parameters in four different steps, the order of which is
    declared first is not relevant.
    '''
    set_ip(self, request)
    set_headers(self, request)
    await get_qparams(self, self.request)
    set_entry_type(self, request)
    set_response_type(self)
