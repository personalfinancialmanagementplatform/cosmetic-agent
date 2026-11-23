# BLINK clean-container rebuild

This recovery path replaces the damaged container filesystem without copying its
Ubuntu libraries into the new image. The image contains application code and
runtime dependencies only. Models, PostgreSQL, Redis, uploaded data, and all
secrets stay outside the image.

## Safety gates

1. Do not delete the old container before `backup-old-container.sh` prints
   `BACKUP_INVENTORY_OK` and the resulting directory is copied or otherwise
   confirmed accessible outside the container overlay.
2. Preserve the existing PVC/NFS and mount it at `/data/blink` in the new pod.
3. Ask the platform administrator to schedule the replacement on a healthy node.
4. Never commit the old container as the final image: it may carry corrupted
   system libraries.
5. Inject secrets using the AI-Stack controlled environment. Do not add `.env`
   files, OAuth secrets, DSNs, Hugging Face tokens, or Cloudflare tokens to the
   image or Git repository.

## Build and publish

Build on a Linux AMD64 builder with enough disk and RAM. The vLLM ROCm extension
is compiled for the MI300X `gfx942` target.

```bash
git clone --branch 1115 --single-branch \
  https://github.com/personalfinancialmanagementplatform/cosmetic-agent.git
cd cosmetic-agent

docker build --platform linux/amd64 \
  -f ops/container-rebuild/Dockerfile \
  -t <private-registry>/blink-ai:1115-rocm64 .

docker push <private-registry>/blink-ai:1115-rocm64
```

Do not publish this image to a public registry even though secrets and models are
excluded. Use the registry supported by AI-Stack or another access-controlled
registry.

## Back up the old container

```bash
bash /var/lib/jenkins/tomod/ops/container-rebuild/backup-old-container.sh
```

For a full model checksum, which can take a long time:

```bash
FULL_MODEL_CHECKSUM=1 \
  bash /var/lib/jenkins/tomod/ops/container-rebuild/backup-old-container.sh
```

## Recreate on a healthy node

- Image: the private `1115-rocm64` image above.
- GPU: one AMD Instinct MI300X (`gfx942`).
- Persistent mount: existing PVC/NFS -> `/data/blink`.
- Application port exposure: keep Nginx/Cloudflare private routing unchanged.
- Environment: use `recovery.env.example` for non-secret settings and inject
  secret values separately.

The default container command is an interactive shell and does not start
production automatically. This prevents accidental model startup before the
mount and runtime are verified.

```bash
/var/lib/jenkins/tomod/ops/container-rebuild/entrypoint.sh verify-image
findmnt -T /data/blink
test -r /data/blink -a -w /data/blink
```

After validation, start the existing models and services without retraining or
redownloading weights:

```bash
/var/lib/jenkins/tomod/ops/container-rebuild/entrypoint.sh start-production
bash /var/lib/jenkins/tomod/ops/runtime/verify_platform.sh
curl -fsS http://127.0.0.1:8010/livez
curl -fsS http://127.0.0.1:8010/readyz
```

The replacement is accepted only when `readyz` reports all required dependencies
as `ok`, the external API works through Cloudflare, and model/config checksums
match the pre-delete inventory.
