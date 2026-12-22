## Allowing authentication/authorization

Go to [auth folder](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/auth/idp_providers) and create an .env file with the next Oauthv2 OIDC Identity Provider Relying Party known information:
```bash
CLIENT_ID=beacon
WELL_KNOWN_ENDPOINT='http://idp:8080/auth/realms/Beacon/.well-known/openid-configuration'
ISSUER='http://localhost:8080/auth/realms/Beacon'
MUST_INCLUDE_BEACON_URL_IN_AUDIENCE=False
```

For Keycloak IDP, an "aud" parameter will need to be added to the token's mappers, matching the Audience for the Keycloak realm.

## Dataset configuration

To state if a dataset is test or not or if is synthetic or not, you have to modify the [datasets_conf.yml](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/conf/datasets/datasets_conf.yml), writing the name of the dataset you want to declare and the two possible variables **isTest** and **isSynthetic** with a boolean value.

## Making a dataset public/registered/controlled

In order to assign the security level for a dataset in your beacon, please go to [datasets_permissions.yml](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/permissions/datasets/datasets_permissions.yml) and add your dataset you wish to assign the permissions for it. The 3 possible options to allow for the dataset are public, registered or controlled, which needs to be in the first item under the dataset name. Public means that authentication is not required, registered means authentication required and controlled means authentication required and with specific permissions for the authenticated user. After that, depending on the security level you assigned to the dataset, you can set a **default_entry_types_granularity**, which will set which is the maximum granularity allowed for this dataset, except for the **entry_types_exceptions**, that can assign a particular granularity for a particular entry type. Beware that the entry type needs to match the entry type id you set for each of the entry type files in their respective conf file: id of analysis, individual, etc. 
```
CINECA_synthetic_cohort_EUROPE_UK1:
  public:
    default_entry_types_granularity: record
    entry_types_exceptions:
      - cohort: boolean

random_dataset:
  registered:
    default_entry_types_granularity: count
    entry_types_exceptions:
      - individual: boolean
```
If you have assigned a controlled security level then you can assign a particular granularity per user and per entry type per user. You can do that by creating a **user-list** array with items that belong to each user and that need to have the following structure:
```
AV_Dataset:
  controlled:
    default_entry_types_granularity: record
    entry_types_exceptions:
      - individual: boolean
    user-list:
      - user_id: 47eff1b1-7621-4570-a0bb-01a719fba0a2
        default_entry_types_granularity: count
        entry_types_exceptions:
          - individual: record
``` 

## Adding permissions and authentication conditionals through GA4GH visas

Now, adding also the option to accept GA4GH visas is implemented. For doing that, go to [visas_conf.yml](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/permissions/ga4gh_visas/visas_conf.yml) and add the visa type as the main key and after that enable it or not, and the URL to grab the keys alongside the accepted issuers with the accepted value to make the visa work. The visa to give permissions for a dataset is *ControlledAccessGrants*. The other visas only are additional conditions to accept the authentication of the user. Bear in mind that *ControlledAcessGrants* will add a boolean granularity level permission, if you want more, you will need to go to datasets_permissions.yml and set this there.

```
AcceptedTermsAndPolicies:
  enabled: False
  issuers:
  - iss: https://id.portal.dev.gdi.lu/realms/gdi
    jwks_uri: https://id.portal.dev.gdi.lu/realms/gdi/protocol/openid-connect/certs
    accepted_values:
      - accepted
  - iss: https://id.portal.gdi.lu//realms/gdi
    jwks_uri: https://id.portal.gdi.lu/realms/gdi/protocol/openid-connect/certs
    accepted_values: 
      - accepted
ResearcherStatus:
  enabled: False
  issuers:
  - iss: https://id.portal.dev.gdi.lu/realms/gdi
    jwks_uri: https://id.portal.dev.gdi.lu/realms/gdi/protocol/openid-connect/certs
    accepted_values: 
      - RESEARCHER
ControlledAccessGrants:
  enabled: False
  issuers:
  - iss: https://rems.test.example.org/
    jwks_uri: https://rems.test.example.org/openid-connect/certs
    accepted_values:
      - https://rems.test.example.org/datasets/test-dataset
``` 

## Access token flow

Here is an illustration showing the acces token Flow that takes place during an authorization bearer request in Beacon PI, that explains how all the configuration above works for your beacon that depends ond the security levels: public, registered and controlled configured for your datasets.

![Audit schema](https://github.com/EGA-archive/beacon-production-prototype/blob/develop_auditing/ri-tools/files/visas_schema.png)
