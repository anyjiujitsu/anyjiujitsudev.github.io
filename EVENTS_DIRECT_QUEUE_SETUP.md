# ANY EVENTS — DEV direct queue producer (free-plan adjustment)

The R2 dashboard indicates native event notifications require a paid plan
for this account. Do not enable a paid plan or create an R2 notification rule.
Use the existing intake Worker as the queue producer instead. The previously
installed DEV publisher, archive/retention, and queue consumer stay unchanged.
Only the intake Worker and its source/config/test files change.

## Stage
Upload the four files in this package to the DEV repository main branch.
The code deployment is separate from GitHub uploads. Keep the currently
deployed intake Worker unchanged until the queue consumer is ready.

1. Cloudflare > Queues: create
   `anyjj-events-publish-dev` and `anyjj-events-publish-dev-dlq`.
2. Configure the previously supplied `anyjj-events-trigger-dev` consumer
   using the previous package's `cloudflare/events-trigger/worker.js` and
   its Wrangler config. Queue consumer uses the 60-second batch window,
   size 10, concurrency 1, 5 retries, and the named DLQ. Configure its
   producer binding to the same queue for delayed run verification; R2
   binding to the DEV bucket; DEV Actions-only PAT as a Worker Secret.
   Enable the consumer after the publisher and archive are verified.
3. On the existing `anyjj-events-intake-dev` Worker, add Queue producer
   binding `EVENTS_TRIGGER_QUEUE` pointing to `anyjj-events-publish-dev`.
   Preserve the existing `EVENTS_INBOX` R2 binding and
   `MUSE_WEBHOOK_TOKEN` secret. Do not change the webhook hostname or
   contract. Set plain text variable `EVENTS_AUTOMATION_ENABLED=false`.
   Replace the Worker code with this package's
   `cloudflare/events-intake/worker.js` and deploy. Test ping and an
   approved test endpoint delivery; neither can enqueue a publication.
4. Set `EVENTS_AUTOMATION_ENABLED=true` on the intake Worker only after
   the consumer is enabled and its bindings are verified. Keep native R2
   notifications disabled (otherwise duplicate notifications are possible).
5. Approve one future event in Muse and do not manually run GitHub Actions.
   Verify the R2 write, Queue, publisher run, archive, and DEV website.
   Then approve two distinct future events in quick succession and check
   batching. If any pending files existed before enabling, process them
   manually with the existing plan/publish workflow.

The webhook awaits R2 and Queue success before acknowledging when automation
is enabled. If a Queue write fails, the response is retryable HTTP 503; the
R2 object remains in the inbox. A repeated identical delivery is allowed to
re-enqueue the key; existing deduplication, pending-key checks and the Git
import ledger keep repeated notifications from duplicating CSV rows. The
response contract is unchanged on success: stage remains "received", not
"published". Only approved deliveries send notifications; test and ping do
not. The message contains the bucket and object key, not raw event data
or any tokens.

Free queues have 24-hour message retention; persistent R2 objects survive
lost/expired notifications. Recover using manual publish if necessary.
The existing publisher's DLQ and bounded verification checks still apply.
This adjustment was tested offline (19 intake tests and 6 consumer scenarios).
Real deployment and end-to-end test remain necessary.

Do not touch PROD or COMPS.
