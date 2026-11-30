# Publish foodie.jamal-dawson.com

This first-publication reference describes DNS/Caddy activation, already reported
successful. Foodie's identity is also user-confirmed deployed; do not repeat this
procedure. For subsequent releases use the [developer workflow](developer-workflow.md);
the [identity rollout runbook](identity-rollout.md) preserves original provenance.

The original first-launch sequence activated the restored, pinned upstream Mealie
deployment before identity cutover. Do not rebuild source, update image versions,
rerun bootstrap/restore or alter the existing Cloud Run website to repeat it.
Current source is ordinary `client/` and `server/` files in the parent repository;
see [source boundaries](../architecture/source-layout.md).

## Preconditions

Complete the [launch safeguards](../plans/cloud-launch.md): strong unique account
password, downloaded current-cloud backup protected off the VM, project billing
alerts, reviewed privacy/signup settings, and healthy runtime/resource baseline.
The budget is a target, not a hard cap. Current account-wide free-tier usage can
change; publishing the site introduces internet traffic.

Run the following through an authenticated Google Cloud CLI on the workstation
or Cloud Shell, **not inside the VM**, where `gcloud` was not installed. Inspect
each result before moving to the next step. These are operational changes, not
commands used to validate documentation.

## 1. Validate the installed proxy configuration

```sh
gcloud compute ssh foodie \
  --project=jamallin --zone=us-east1-b --tunnel-through-iap \
  --command='sudo docker compose -p foodie-cloud -f /opt/foodie/compose.yaml --profile public run --rm --no-deps caddy caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile'
```

This may download the pinned Caddy image and initialize its persistent storage.
Compose `run` does not publish service ports unless explicitly requested; no
`--service-ports` option is used. Validation does not start the public proxy.
Do not proceed unless it reports a valid configuration and exits successfully.

## 2. Create only the new A record

```sh
gcloud dns record-sets create foodie.jamal-dawson.com. \
  --project=jamallin --zone=jamal-dawson-com \
  --type=A --ttl=300 --rrdatas=34.75.106.75
```

This creates a record; it does not overwrite an existing record. If it reports a
conflict, stop and inspect the exact hostname's A/AAAA/CNAME records instead of
updating or deleting them blindly. Do not alter apex, `www`, MX, or nameservers.
Do not add AAAA without configured/tested VM IPv6.

Allow DNS to propagate. The A answer should become `34.75.106.75`:

```sh
nslookup foodie.jamal-dawson.com
```

If it remains absent, compare the managed zone's nameservers against the domain's
actual delegation. Do not change delegation as an automatic troubleshooting step.

## 3. Start HTTPS

```sh
gcloud compute ssh foodie \
  --project=jamallin --zone=us-east1-b --tunnel-through-iap \
  --command='sudo docker compose -p foodie-cloud -f /opt/foodie/compose.yaml --profile public up -d --wait --wait-timeout 300'
```

Caddy publishes TCP 80/443 and obtains/renews the hostname certificate. Mealie
stays bound to VM localhost and its private Docker bridge. No paid load balancer
or managed database is added. Compose readiness is not proof of certificate
issuance; DNS/ACME validation may need additional time.

## Verify and retain recovery

Open `https://foodie.jamal-dawson.com` without the local tunnel. Verify a trusted
certificate, HTTP-to-HTTPS redirect, original-account login, private recipes and
signup prohibition. A signed-out session must not reveal private recipe content.
Foodie branding/source availability is now user-confirmed with reported public
checks; that does not prove private VM receipt/data-audit acceptance or all
account/browser checks. Keep those follow-ups in the launch plan.

If TLS fails after propagation, inspect bounded operational logs on the VM:

```sh
sudo docker compose -p foodie-cloud -f /opt/foodie/compose.yaml --profile public logs --tail 50 caddy
```

Do not share cookies, bearer tokens, private keys, or browser HAR exports. Do not
disable certificate checking, expose port 9925, or weaken CORS as a workaround.
Monitor RAM/swap/disk and backup behavior after launch. Keep Bumblebee and the
off-VM backup until the cloud copy is accepted; write recipes in one place only.
Scheduled off-VM backups remain a separate operational task unless configured
and tested explicitly.

## Withdraw public access without deleting data

If necessary, stop only Caddy:

```sh
gcloud compute ssh foodie \
  --project=jamallin --zone=us-east1-b --tunnel-through-iap \
  --command='sudo docker compose -p foodie-cloud -f /opt/foodie/compose.yaml --profile public stop caddy'
```

Mealie and all volumes remain intact and private tunnel access still works.
Never use `down -v`, remove data volumes, or change website records as a rollback.
