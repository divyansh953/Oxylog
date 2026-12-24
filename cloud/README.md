# Private team dashboard

Use one host and one [Neon](https://neon.com/) project per monitoring site. Only the function accesses Postgres. The host uploads using a separate write key. Readers use individual read-only keys. Anyone with a viewer key can see and export the latest summaries, so share it privately and remove it from the function's secrets to revoke access.

## Deploy

1. Create a free Neon project with scale to zero. Run [schema.sql](schema.sql) once in its SQL editor. Use a database role with access to the Oxylog schema.
2. Generate separate random keys locally for the uploader and each reader. For example, run `python -c "import secrets; print(secrets.token_urlsafe(32))"` separately for each one. Never put the output into GitHub.
3. From the repository root run `npm ci --prefix cloud` and `node cloud/build.mjs`. The bundle is `dist/index.mjs`. Deploy it as the entry point of a Node.js 24 Neon Function named `monitor`, with the branch database URL supplied as `DATABASE_URL`. Set `UPLOAD_KEY` and a comma-separated `VIEW_KEYS` list in the function secrets. The browser receives none of these secrets from the function.
4. Create a private `secrets/host.json` on the USB computer. Use the HTTPS function root URL, including the trailing slash, with no query parameters. Restart the launcher.

```json
{
  "url": "https://your-function.example/",
  "upload": "replace-with-your-upload-key"
}
```

5. Open the function URL and enter a viewer key. It stays in page memory until the page reloads. Use **Sign out** on shared machines. A provisioned test host can store its owner key separately in `secrets/owner.txt` for the optional browser test. Protect this folder with your operating system account. Never distribute the working directory with private files.

## Data and limits

The Windows launcher syncs completed ten-second buckets during lab sessions. Each includes the last value, range, count, timestamp and any gap. Incident changes can sync sooner. The private view refreshes about every 15 seconds while visible, infers freshness from uploads, and exports the latest 90 summaries. Inspect the local dashboard for direct USB status and full-resolution CSV. Settings and incident records exclude addresses and passwords.

The database removes readings and closed incidents older than 30 days on subsequent uploads, measured from observation or incident start. Open incidents remain. Replaying a batch updates the same keys. For lower usage run `python runtime.py --open` to sync in 30-minute batches plus incident changes. The private display flags older readings as stale even when local capture continues.

[Free plan allowances](https://neon.com/docs/introduction/plans) are finite. Close idle team tabs and stop live sessions when finished. Continuous live use can exhaust free compute or transfer. Local capture and SMTP operate independently of Neon. Remove the local host configuration and restart to disable cloud sync. To roll back a dashboard change, rebuild and redeploy the previous bundle with the same secrets.
