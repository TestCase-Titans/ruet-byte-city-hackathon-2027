# Deploying Golden Hour on the server

One VPS, one Docker Compose file: Caddy (HTTPS and the frontend), the backend, PostgreSQL, and the server's own Test Runner for rehearsals (plan §15).

## 1. First time (about 10 minutes)

1. Point the subdomain's DNS A record at the server. Open ports 80 and 443 only.
2. Install Docker and the Compose plugin, then clone the repository.
3. Create `.env` in the repository root. It is ignored by Git; never commit it.

   ```bash
   SITE_DOMAIN=golden.example.com          # the team's subdomain
   POSTGRES_PASSWORD=<long random string>
   CITY_KEY=<Test Runner key>              # same team reference gives the same key
   # When the Evaluator's email arrives:
   EVAL_CITY_URL=
   EVAL_CITY_KEY=
   # LLM (phase 5):
   GOOGLE_API_KEY=
   # Portal accounts for the submission form (passwords made only for today):
   ADMIN_EMAIL=
   ADMIN_PASSWORD=
   BCB_OFFICER_EMAIL=
   BCB_OFFICER_PASSWORD=
   NEON_OFFICER_EMAIL=
   NEON_OFFICER_PASSWORD=
   ```

4. Start everything: `scripts/server-up.sh`
5. Create the portal accounts:

   ```bash
   docker compose -f deploy/docker-compose.server.yml --env-file .env exec backend python -m app.seed_users
   ```

6. Register the team on the server's Test Runner. Its dashboard shows the key without a login, so it is only on the server's loopback. From a laptop: `ssh -L 12028:127.0.0.1:12027 <server>`, then open `http://localhost:12028`. Use the **same team reference** as on the laptops, and the event URL `http://backend:8000/events`.

## 2. Checks

| Check | Command | Pass |
|---|---|---|
| Health | `curl -i https://$SITE_DOMAIN/health` | `200`, no redirect |
| Event URL | `curl -i -X POST https://$SITE_DOMAIN/events` | `401` straight away (wrong key), no `30x` |
| Documents | `scripts/check-city.sh` | `HTTP 200 - documents: 97` |
| A run | `scripts/start-run.sh test-1 9` | All banks connect; both cases close in the portal |
| Test Runner is private | `curl -m 5 http://<server-ip>:12027` from outside | Fails |
| Private logs | `scripts/check-private-logs.sh` | `PASS` |

## 3. Stop, restart, update (also for the submission form)

```bash
docker compose -f deploy/docker-compose.server.yml --env-file .env stop backend     # stop
docker compose -f deploy/docker-compose.server.yml --env-file .env start backend    # start again
docker compose -f deploy/docker-compose.server.yml --env-file .env restart backend  # restart
scripts/server-up.sh                                                                # update to main
```

A restart keeps all data (volume `pgdata`). After a restart the backend catches up from the city's inbox by itself. **Never run `down -v`.**

## 4. Switch to the Evaluator

1. Put the emailed URL and key into `.env` as `EVAL_CITY_URL` and `EVAL_CITY_KEY`.
2. `docker compose -f deploy/docker-compose.server.yml --env-file .env up -d backend`
3. `scripts/check-city.sh evaluator` must print `HTTP 200 - documents: 97`.

Both sources stay configured: each event is matched to its source by its key, and runs of the two never mix (plan R3).

## 5. Submission form (rulebook §13)

- Event API URL: `https://$SITE_DOMAIN/events`
- Front-end URL: `https://$SITE_DOMAIN`, with the admin, BCB and NEON logins from `.env`
- GitHub: the commit on `main` that is deployed (`git rev-parse HEAD` on the server)
- Stop and restart: section 3 above
