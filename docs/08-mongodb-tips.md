# MongoDB

GH Beacon PI uses MongoDB for application data and searchable audit metadata.

This document describes operational considerations for the MongoDB deployment. Confirm the exact MongoDB version, database names, collection names, indexes, and migration procedures against the configuration and code in the deployed version.

## Deployment considerations

- Use a persistent volume for MongoDB data.
- Keep database credentials out of source control.
- Restrict network access to MongoDB to services that require it.
- Use backups before upgrades, migrations, or destructive maintenance.
- Monitor disk capacity and database availability.

The current audit-chain design uses a standalone MongoDB deployment. It does not require a replica set for the single-consumer processing model described in [Auditing](auditing.md).

## Backups

Create and verify a backup before performing any operation that could modify or replace database data.

A typical logical backup can be made with `mongodump`:

```bash
mongodump \
  --uri="$MONGODB_URI" \
  --out="./mongodb-backup"
```

Restore into a controlled target using `mongorestore`:

```bash
mongorestore \
  --uri="$MONGODB_RESTORE_URI" \
  "./mongodb-backup"
```

Set `MONGODB_URI` and `MONGODB_RESTORE_URI` to the appropriate connection strings. Protect backup files because they may contain sensitive data.

A successful backup command is not sufficient by itself: periodically test restoration and verify that the restored collections and indexes are usable.

## Indexes

Indexes are part of the application's operational requirements. They support query performance and, where configured, enforce uniqueness.

## Upgrading mongoDB

As mongoDB version 5 is [end of life](https://github.com/EGA-archive/beacon2-pi-api/issues/161), two new images for versions 6 and 7 of mongoDB are now available. Just comment and uncomment the image you prefer. **The mongoDB image that is recommended for production is the one at version 7 (default one).**

### Upgrading MongoDB to version 6 from a container with an existing data for version 5

This version is compatible with previous version 5. Just build the container with the version 6 uncommented and you will be ready to use it without further actions on your side.

### Upgrading MongoDB to version 7 from a container with an existing data for version 5

If your container you want to upgrade is version 5 and you want version 7, first you will have to rebuild the container with the version 6. After that you will need to go to the mongoshell of the container:

```bash
docker exec -it mongoprod mongosh
```

And go to admin database:

```bash
use admin
```

Once authenticated, you will need to make your mongodb instance upgrades compatible with version 6 by executing the following command:

```bash
db.adminCommand({ setFeatureCompatibilityVersion: "6.0" })
```

After that, stop the container, comment version 6 and uncomment image for version 7 and rebuild the container and your mongoDB will be upgraded to version 7.

### Upgrading MongoDB to version 8 from a container with an existing data for version 7

If your container you want to upgrade is version 7 and you want version 8, the procedure is a bit more complex than for other mongo version updates.

First of all, you will need to dump your database executing the following command:

```bash
docker exec mongoprod mongodump \                  
  -u root \
  -p example \
  --authenticationDatabase admin \
  --out /data/db/dump
```

After that, you will need to copy out the dumped files from the volume to your root local filesystem:
```bash
cp -r ./beacon/connections/mongo/data/db/dump ./dump
```

After that, delete completely the mongo instance with version 7:
```bash
docker stop mongoprod
docker rm mongoprod
```

And the persistent data remaining:
```bash
rm -r beacon/connections/mongo/data/db
```

If all steps before have completed successfully, comment version 7 and uncomment version 8 for db service (mongo) at `docker-compose.yml` file. Then, build the mongo instance with version 8:
```bash
docker compose up -d --build db  
```

Copy the dumped files to the persistent folder in your new mongo version 8 instance:
```bash
cp -r ./dump ./beacon/connections/mongo/data/db 
```

And restore the dumped files to be compatible with version 8 of mongo instance:
```bash
docker exec mongoprod mongorestore \            
  -u root \
  -p example \
  --authenticationDatabase admin \
  --drop \
  /data/db/dump
```

Then remove the dumped files that have already been inserted to your new mongo instance with version 8:
```bash
rm -r dump 
```

And reindex the data:
```bash
docker exec beaconprod python -m beacon.connections.mongo.reindex
```

### Downgrading MongoDB to version 5 from an exising mongodb container with a greater version

First, you will have to build the mongodb container using version 6. When up and running, execute the next commands:

```bash
docker exec -it mongoprod mongosh
```

And go to admin database:

```bash
use admin
```

Once authenticated, you will need to make your mongodb instance upgrades compatible with version 6 by executing the following command:

```bash
db.adminCommand({ setFeatureCompatibilityVersion: "5.0" })
```

After that, stop the container, comment version 6 and uncomment image for version 5 and rebuild the container and your mongoDB will be downgraded to version 5.

### TLS configuration

To enable TLS for the Becaon API set `beacon_server_crt` and `beacon_server_key` to the full paht of the server certificate and server key in `beacon/conf/conf.py` file.

#### TLS secured MongoDB

Edit the file `beacon/connections/mongo/conf.py` and set `database_certificate` to the full path to the client certificate. If a private CA is used also set the `database_cafile` to the full path to the CA certificate.

* The MongoDB client certificate should be in the combined PEM format `client.key + "\n" + client.crt`

For more information and have a testing on TLS, please go to [mongoDB official documentation website](https://www.mongodb.com/docs/v7.1/appendix/security/appendixA-openssl-ca/).

## Troubleshooting

Check the MongoDB container logs:

```bash
docker compose logs --tail=200 mongoprod
```

Check:

- Whether the container is running.
- Whether the configured credentials are accepted.
- Whether the database is reachable from the Beacon and audit-consumer containers.
- Whether the persistent volume is mounted correctly.
- Whether required indexes exist.
- Whether the database has sufficient disk space.
