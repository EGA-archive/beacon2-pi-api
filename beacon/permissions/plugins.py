import yaml
from beacon.exceptions.exceptions import NoPermissionsAvailable
from beacon.response.classes import SingleDatasetResponse
from beacon.permissions.utils import return_found_granularity_in_exceptions, return_granularity_and_exceptions
from beacon.conf.conf_override import config
from beacon.auditing.decorators.audit_authorization import audit_authorization

class Permissions():
    """Base class, just to agree on the interface."""
    def __init__(self, *args, **kwargs):
        pass

    async def initialize(self):
        raise NotImplementedError('Overload this function in a subclass')

    async def get(self, user_id, requested_datasets=None):
        """Return an iterable for the granted datasets for the given user_id and within a requested list of datasets."""
        raise NotImplementedError('Overload this function in a subclass')

    async def close(self):
        raise NotImplementedError('Overload this function in a subclass')

class DummyPermissions(Permissions):
    async def initialize(self):
        pass

    @audit_authorization
    async def get_permissions(self, user_id, requested_datasets=None, testMode=False, entry_type_id=None, visa_datasets=None, audit_enabled=False):
        # Initialize the list of datasets that will be returned depending on the permissions.
        datasets = []
        try:
            # Open the permissions config file and save it in a dictionary.
            with open("/beacon/permissions/datasets/datasets_permissions.yml", 'r') as pfile:
                datasets_permissions = yaml.safe_load(pfile)
            pfile.close()
            if datasets_permissions is None:
                raise Exception('issue with datasets_permissions.yml, check if it exists or is not empty and see if there is any header missing')
            if visa_datasets!=None:
                for visa_dataset in visa_datasets:
                    if visa_dataset in datasets_permissions:
                        if 'controlled' not in datasets_permissions[visa_dataset]:
                            datasets_permissions[visa_dataset]["controlled"]={"default_entry_types_granularity": "boolean", "user-list": [{"user_id": user_id}]}
                        else:
                            # An operator-configured controlled tier exists: keep its granularity and add the 
                            # visa holder to its user-list, since only listed users are granted the controlled tier.
                            ctrl = datasets_permissions[visa_dataset]["controlled"]
                            if ctrl.get("user-list") is None:
                                ctrl["user-list"] = []
                            ctrl["user-list"].append({"user_id": user_id})
                    else:
                        datasets_permissions[visa_dataset]={"controlled": {"default_entry_types_granularity": "boolean", "user-list": [{"user_id": user_id}]}}
            if testMode == True:
                # If the testMode is requested, open the datasets configuration file and save it in a dictionary.
                with open("/beacon/conf/datasets/datasets_conf.yml", 'r') as confile:
                    datasets_conf = yaml.safe_load(confile)
                confile.close()
                if datasets_conf is None:
                    raise Exception('issue with datasets_conf.yml, check if it exists or is not empty')
                # Initialize the list of test datasets that will be returned depending on the permissions.
                test_datasets=[]
                # Iterate the datasets configuration dictionary and get the test datasets ids.
                for confdataset, confvalue in datasets_conf.items():
                    for key, value in confvalue.items():
                        if key == 'isTest':
                            if value == True:
                                test_datasets.append(confdataset)
            definitive_granularity_per_dataset={}
            # Iterate through the datasets permissions.
            for dataset, security_level_dict in datasets_permissions.items():
                if requested_datasets != None and requested_datasets != []:
                    if dataset not in requested_datasets:
                        continue
                if testMode == True:
                    # In case testMode is active, get rid of the datasets that are not meant for testMode.
                    if dataset not in test_datasets:
                        continue
                # Initialize the default granularity and granularity restrictions to return.
                default_granularity = None
                granularity_exceptions = None
                # Get the default granularity and any granularity restriction to return for the dataset and user (in case there is authentication).
                default_granularity, granularity_exceptions, security_level = return_granularity_and_exceptions(self, security_level_dict, user_id, default_granularity, granularity_exceptions)
                if security_level==None:
                    continue
                # If there is any restriction apply it to the max granularity to return.
                if granularity_exceptions != None:
                    default_granularity=return_found_granularity_in_exceptions(self, granularity_exceptions, default_granularity, entry_type_id)
                if default_granularity is None:
                    default_granularity = 'boolean'
                if dataset not in definitive_granularity_per_dataset:
                    definitive_granularity_per_dataset[dataset]={}
                definitive_granularity_per_dataset[dataset][security_level]=default_granularity
            # If there is a default granularity, return it instantiating initially the datasets with their name and the default granularity.
            for dataset, security_level_dict in definitive_granularity_per_dataset.items():
                datasetInstance = SingleDatasetResponse(
                    dataset=dataset,
                    granularity=next(iter(security_level_dict.values())),
                    security_level=next(iter(security_level_dict.keys()))
                )
                datasets.append(datasetInstance)
            if datasets == []:
                raise NoPermissionsAvailable('Unauthorized. Not enough permissions to query any dataset.')      
            return datasets
        except NoPermissionsAvailable as e:
            raise(e)
        except Exception as e:
            raise(e)

    async def close(self):
        pass