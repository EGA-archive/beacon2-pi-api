## S3-Compatible Storage and Immutable Audit Archiving

Beacon Production Implementation uses [SeaweedFS](https://github.com/seaweedfs/seaweedfs) to provide S3-compatible object storage for audit archives. The storage configuration supports immutable retention through S3 Object Lock.

Follow these steps to deploy the storage services.

### 1. Navigate to the audit-storage directory

From the repository root, navigate to the `audit-storage` directory:

```bash
cd audit-storage
```

### 2. Configure environment variables

Create a `.env` file in the `audit-storage` directory:

```bash
touch .env
```

Add the following configuration, replacing the example values with your own:

```dotenv
# S3 endpoint used by Beacon to access object storage
# Local development example:
S3_ENDPOINT=http://s3:8333

# Production example:
# S3_ENDPOINT=https://s3.yourdomain.com

# Audit writer credentials
AUDIT_WRITER_ACCESS_KEY=beacon_writer_key
AUDIT_WRITER_SECRET_KEY=replace_with_a_long_random_secret

# Audit reader credentials
AUDIT_READER_ACCESS_KEY=beacon_reader_key
AUDIT_READER_SECRET_KEY=replace_with_a_long_random_secret

# Storage administrator credentials
STORAGE_ADMIN_ACCESS_KEY=storage_admin_key
STORAGE_ADMIN_SECRET_KEY=replace_with_a_long_random_secret

# Audit retention period, expressed in days
AUDIT_RETENTION_DAYS=30
```

**Configuration notes:**

- `S3_ENDPOINT`: The complete S3 endpoint URL used by Beacon. It can be an internal Docker service address, an IP address with a port, or a public DNS name using HTTPS. For example, `http://s3:8333` for an internal Docker network or `https://s3.yourdomain.com` for a production deployment.
- `AUDIT_WRITER_*`: Credentials used by Beacon to upload audit archives. This identity should have only the permissions required to write audit objects.
- `AUDIT_READER_*`: Credentials used to retrieve and verify archived audit objects. Grant only the necessary read permissions.
- `STORAGE_ADMIN_*`: Administrative credentials used to initialize the storage environment, create buckets and configure Object Lock and retention policies. These credentials should not be used by the Beacon API.
- `AUDIT_RETENTION_DAYS`: Number of days audit objects must remain protected under the configured retention policy.

**Security considerations:**

- Generate unique, strong secrets for every credential.
- Never commit `.env` to Git. Ensure it is included in `.gitignore`.
- Do not use the example credentials in production.
- Keep storage administrator credentials separate from application credentials.
- Production deployments should use HTTPS and persistent storage.

### 3. Start the storage services

Build and start the containers in detached mode:

```bash
docker compose up -d --build
```

### 4. Verify the deployment

Check that the containers are running:

```bash
docker compose ps
```

Inspect the service logs if necessary:

```bash
docker compose logs -f
```

Once the storage services are running, configure Beacon Production Implementation with the same `S3_ENDPOINT` and the appropriate audit writer credentials.