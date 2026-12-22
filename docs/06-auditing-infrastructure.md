## Auditing Infrastructure

Beacon Production Implementation supports an audit-trailing infrastructure designed to capture API activity, monitor configuration-file changes, and store audit records in an immutable archive.

The auditing infrastructure consists of four main components:

- **S3-compatible storage (SeaweedFS):** Stores archived audit records and enforces object retention policies.
- **RabbitMQ:** Acts as the message broker, allowing Beacon and the File Monitor to publish audit events asynchronously.
- **API Audit Consumer:** Processes API audit events, maintains the integrity hash chain, stores searchable audit metadata in MongoDB, and archives audit records in S3 storage.
- **File Monitor:** Monitors selected configuration files for changes and publishes corresponding audit events to RabbitMQ.

![Audit schema](https://github.com/EGA-archive/beacon-production-prototype/blob/develop_auditing/ri-tools/files/Audit_schema.png)

### 1. Deploy S3-compatible storage

First, deploy the S3-compatible storage infrastructure by following the instructions in the dedicated deployment guide:

[S3 Storage and Immutable Audit Archiving](https://github.com/EGA-archive/beacon2-pi-api/tree/develop_auditing/audit-storage/README.md)

Make sure the storage services are running and that the audit bucket has been initialized with the required Object Lock and retention configuration.

### 2. Configure the auditing services

To enable auditing, first change the variable **auditing_enabled** value to **True** in the `beacon/connections/mongo/conf.py` file.

Then, from the repository root, create an `.env` file:

```bash
touch .env
```

Add the following environment variables:

```dotenv
# S3-compatible storage configuration
AUDIT_STORAGE_ENDPOINT=http://host.docker.internal:8333
AUDIT_STORAGE_BUCKET=beacon-audit-locked

# Audit writer credentials
AUDIT_STORAGE_ACCESS_KEY=beacon_writer_key
AUDIT_STORAGE_SECRET_KEY=replace_with_the_writer_secret

RABBITMQ_URL=amqp://audit_user:audit_password@rabbitmq:5672/
```

**Configuration notes:**

- `AUDIT_STORAGE_ENDPOINT`: Complete S3 endpoint URL used by the auditing services to access SeaweedFS. It must be reachable from the containers running Beacon and the audit consumers.
- `AUDIT_STORAGE_BUCKET`: Name of the bucket where audit archives are stored.
- `AUDIT_STORAGE_ACCESS_KEY` and `AUDIT_STORAGE_SECRET_KEY`: Credentials used by the auditing services to upload audit archives. These must match the audit writer credentials configured in the S3 storage deployment.

For local development using Docker Desktop on macOS, `http://host.docker.internal:8333` can be used when SeaweedFS exposes its S3 port on the host.

For production deployments, use the appropriate HTTPS DNS endpoint, for example:

```dotenv
AUDIT_STORAGE_ENDPOINT=https://s3.yourdomain.com
```

### 3. Deploy the auditing services

Once the storage infrastructure and environment variables are configured, start the required Beacon and auditing containers:

```bash
docker compose up -d --build \
  beaconprod \
  rabbitmq \
  beacon-auditing-consumer \
  file-monitor
```

This command builds and starts the specified services in detached mode.

### 4. Verify the deployment

Check that the containers are running:

```bash
docker compose ps
```

Inspect the RabbitMQ, API Audit Consumer and File Monitor logs:

```bash
docker compose logs -f rabbitmq beacon-auditing-consumer file-monitor
```

Verify that:

- RabbitMQ is running and accepting connections.
- The API Audit Consumer is connected to RabbitMQ and MongoDB.
- The File Monitor is running and monitoring its configured files.
- Audit events are being processed and archived in the S3-compatible storage.
- Archived objects have the expected Object Lock retention configuration.

Once all components are running, Beacon PI's audit infrastructure is ready to process API audit events and File Monitor events.

