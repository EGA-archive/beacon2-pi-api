## Prerequisites

You should have installed:

- [Docker](https://docs.docker.com/engine/install/)
- [Docker Compose](https://docs.docker.com/compose/install/)
- Data from [RI TOOLS](https://github.com/EGA-archive/beacon2-ri-tools-v2). Please, bear in mind that the datasetId for your records must match the id for the dataset in the /datasets entry type. 

## Light up the database and the Beacon

### Up the containers

If you are using a build with all the services in the same cluster, you can use:

```bash
docker compose up -d --build beaconprod db
```

Alternatively. if you are updating the BeaconPI instance from a previous version, it is recommended to use the next commands:

```bash
docker stop beaconprod db
docker compose build --no-cache beaconprod db
docker compose up -d --force-recreate beaconprod db
```

Note: If you have an Apple Silicon Mac and use [Colima](https://github.com/abiosoft/colima) as your container runtime, you may have to change the default Colima settings for the Mongo docker container to start correctly.
See [Fredrik Mørstad](https://stackoverflow.com/users/11494958/fredrik-m%c3%b8rstad)'s answer to [this stackoverflow post](https://stackoverflow.com/questions/67498836/docker-chown-changing-ownership-of-data-db-operation-not-permitted) for guidance on how to resolve this issue.

#### Load the data

To load the database (mongo) just copy your files in the data folder. Then, locate yourself in the mongo folder:

```bash
cd beacon/connections/mongo
```

And execute the next commands (only the ones you need):

```bash
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/datasets.json --collection datasets
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/individuals.json --collection individuals
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/cohorts.json --collection cohorts
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/analyses.json --collection analyses
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/biosamples.json --collection biosamples
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/genomicVariations.json --collection genomicVariations
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/runs.json --collection runs
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/targets.json --collection targets
	docker exec mongoprod mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --file /data/caseLevelData.json --collection caseLevelData
```

Alternatively, now also you can have your json gzipped and insert them in a one step injection with the next commands:

```
gunzip --stdout genomicVariations.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection genomicVariations'
gunzip --stdout analyses.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection analyses'
gunzip --stdout biosamples.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection biosamples'
gunzip --stdout datasets.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection datasets'
gunzip --stdout cohorts.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection cohorts'
gunzip --stdout runs.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection runs'
gunzip --stdout individuals.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection individuals'
gunzip --stdout targets.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection targets'
gunzip --stdout caseLevelData.json.gz | docker exec -i mongoprod sh -c 'mongoimport --jsonArray --uri "mongodb://root:example@127.0.0.1:27017/beacon?authSource=admin" --collection caseLevelData'
```

This loads the JSON files inside of the `data` folder into the MongoDB database container. Each time you import data you will have to create indexes for the queries to run smoothly. Please, check the next point about how to Create the indexes.

#### Create the indexes

Remember to do this step every time you import new data!!

You can create the necessary indexes running the following Python script:

```bash
docker exec beaconprod python -m beacon.connections.mongo.reindex
```

#### Fetch the ontologies and extract the filtering terms

> This step consists of analyzing all the collections of the Mongo database for first extracting the ontology OBO files and then filling the filtering terms endpoint with the information of the data loaded in the database.

You can automatically fetch the ontologies and extract the filtering terms running the following script:

```bash
docker exec beaconprod python -m beacon.connections.mongo.extract_filtering_terms
```

#### Get descendant and semantic similarity terms

*  If you have the ontologies loaded and the filtering terms extracted* , you can automatically get their descendant and semantic similarity terms by following the next two steps:

1. Add your .obo files inside [ontologies](https://github.com/EGA-archive/beacon-production-prototype/tree/main/beacon/connections/mongo/ontologies) naming them as the ontology prefix in lowercase (e.g. ncit.obo) and rebuild the beacon container with:

2. Run the following script:

```bash
docker exec beaconprod python -m beacon.connections.mongo.get_descendants
```

#### Check the logs

Check the logs until the beacon is ready to be queried:

```bash
docker compose logs -f beaconprod
```


## Services available in Docker Compose

The Docker Compose configuration can run the Beacon API together with its database, optional user interfaces, identity provider, data-preparation tools, and auditing infrastructure. You do not need to start every service for every deployment. Select the services required by your environment.

### Core Beacon services

| Service | Purpose | Notes |
|---|---|---|
| `beaconprod` | Beacon v2 Production Implementation API | Exposes the API on port `5050`. It mounts the Beacon configuration, permissions, models, connections, custom schemas, and log directories from the host. |
| `db` | MongoDB database used by the Beacon deployment | The container name is `mongoprod`. The supplied configuration uses MongoDB `8.2.7` and a mounted `mongod.conf`. |
| `postgres` | Additional PostgreSQL database service | Uses PostgreSQL 16 and initializes the database from `beacon/connections/postgres/init.sql`. This is separate from the PostgreSQL database used by Keycloak (`idp-db`). |

### Optional management and identity services

| Service | Purpose | Notes |
|---|---|---|
| `mongo-express` | Web-based MongoDB administration interface | Available at `http://localhost:8081` when running. Use it as an optional database-management tool. |
| `idp` | Keycloak identity provider | Provides an identity provider for Beacon authentication when required. The supplied Compose configuration uses the `sleighzy/keycloak` image and imports `beacon/auth/realms/beacon-realm.json`. |
| `idp-db` | PostgreSQL database for Keycloak | Stores Keycloak data. It is attached only to the `idp-priv` network, while `idp` is connected to both `idp-priv` and `pub`. |
| `admin-ui` | Web interface for managing Beacon configuration | This service is still under development. It is exposed on port `3001`; do not consider it a required component for a production deployment. |

The Keycloak services are optional if your deployment does not require this identity-provider instance. To start Keycloak and its database:

```bash
docker compose up -d idp idp-db
```

Compose will also start `idp-db` because it is a dependency of `idp`.

To start the MongoDB administration interface:

```bash
docker compose up -d mongo-express
```

To start the Admin UI while testing its development version:

```bash
docker compose up -d --build admin-ui
```

### Data preparation and user-interface services

| Service | Purpose | Notes |
|---|---|---|
| `beacon-ri-tools` | GA4GH Beacon RI data-preparation and validation tools | Uses the published `beacon2-ri-tools-v2` image and mounts the local input, configuration, output, and reference-data directories. |
| `phenopackets-to-BFF` | Phenopackets-to-BFF conversion service | Uses the published EGA image and mounts the local examples directory. |
| `templateUI` | Beacon template user interface | Exposes the UI on port `3000` and mounts its configuration directory read-only. |

Deploy them each them individually with:

```bash
docker compose up -d --build <service name>
```

### Auditing services

| Service | Purpose | Notes |
|---|---|---|
| `rabbitmq` | Message broker for audit events | Exposes AMQP on port `5672` and the RabbitMQ management interface on port `15672`. |
| `beacon-auditing-consumer` | Shared audit-event consumer | Consumes audit events from RabbitMQ and stores audit information in MongoDB and the configured S3-compatible storage. |
| `file-monitor` | Watches configured files and publishes audit events | Publishes file-change events to RabbitMQ. It is a producer; it does not require a separate consumer. |

For the full auditing setup, including S3-compatible storage configuration and deployment, see [Auditing Infrastructure](06-auditing-infrastructure.md).

### Starting services

Start only the core API and MongoDB services with:

```bash
docker compose up -d --build beaconprod db
```

Start the API, MongoDB, and auditing services with:

```bash
docker compose up -d --build \
  beaconprod \
  db \
  rabbitmq \
  beacon-auditing-consumer \
  file-monitor
```

Start all services defined in the Compose file with:

```bash
docker compose up -d --build
```

Starting the complete stack also starts optional components such as Keycloak, Mongo Express, the Admin UI, RI Tools, and the template UI. Review the service list and configuration before using this command in a production environment.

### Configuration and security notes

- The usernames and passwords shown in the Compose configuration are example values. Replace default or placeholder credentials with strong, deployment-specific secrets before exposing services beyond a trusted development environment.
- The Compose file publishes several service ports on the Docker host. Restrict access to management interfaces such as Mongo Express, the Keycloak administration interface, and the RabbitMQ management UI using your deployment's network and firewall configuration.
