# ipad-dashboard

A wall dashboard for an old iPad (iPad 2, iOS 9, Safari 9): calendar, reminders,
and a week of weather on one screen.

**No Apple credentials on the server.** An iPhone shortcut sends only the titles
and dates you select. The iPad only displays a page.

```
iPhone shortcut --HTTPS + token--> container on the VPS <--HTTPS + password-- iPad
                                         |
                                         +--> Open-Meteo (weather, no API key)
```

> This repository is public. Secrets live in `.env` and personal data in the
> `dashboard-data` Docker volume. Neither is ever committed.

## 1. Install on the VPS

```sh
git clone https://github.com/cdivriotis97/ipad-dashboard.git
cd ipad-dashboard
./scripts/init-env.sh      # creates .env (mode 600) with random secrets
nano .env                  # set the weather location, read the token and password
docker compose up -d --build
curl http://127.0.0.1:8088/healthz   # ok
```

## 2. Reverse proxy (HTTPS)

The container listens on `127.0.0.1:8088` only. Point a subdomain at the VPS, then:

Caddy:

```
dashboard.example.com {
  reverse_proxy 127.0.0.1:8088
}
```

Nginx, inside a `server` block that already has a certificate:

```
location / {
  proxy_pass http://127.0.0.1:8088;
  proxy_set_header Host $host;
}
```

A proxy that itself runs in Docker cannot reach `127.0.0.1` on the host. Attach
this service to the proxy network in a `docker-compose.override.yml` (ignored by
Git) and target `ipad-dashboard:8000`.

Keep TLS 1.2 enabled: iOS 9 does not support TLS 1.3.

## 3. Test the push

This replaces the displayed reminders with one test line:

```sh
TOKEN=$(sed -n 's/^PUSH_TOKEN=//p' .env)
curl https://dashboard.example.com/api/push \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"reminders": "|Home|It works"}'
```

## 4. iPhone shortcut

Labels are those of a French iPhone and may vary slightly between iOS versions.
In **Raccourcis**, create a shortcut:

1. **Rechercher des événements de calendrier**: start date within the next
   21 days (the screen shows two weeks), and only the calendars to display.
2. **Répéter avec chaque élément** over the result, containing one **Texte** action:
   `Début|Fin|Toute la journée|Calendrier|Titre`
   Each field is a property of *Élément répété*. Tap the two dates and choose the
   **ISO 8601** format with the time included.
3. **Combiner le texte**: *Résultats de la répétition*, separated by new lines.
4. **Définir la variable** `Events`.
5. **Rechercher des rappels**: not completed, and only the lists to display.
6. **Répéter avec chaque élément**, containing one **Texte** action:
   `Échéance|Liste|Titre` (ISO 8601 with time again).
7. **Combiner le texte** with new lines, then **Définir la variable** `Reminders`.
8. **Obtenir le contenu de l'URL**: `https://dashboard.example.com/api/push`
   - Method: POST
   - Header `Authorization`: `Bearer <PUSH_TOKEN>`
   - JSON body, two text fields: `events` = `Events`, `reminders` = `Reminders`
9. **Afficher le résultat** while testing. The reply counts accepted and rejected
   lines. Remove this action afterwards.

Then **Automatisation > Heure de la journée**, several times a day, with
**Exécuter immédiatement**.

Do not share this shortcut: it contains the token.

## 5. iPad

1. Open the address in Safari. If the certificate is refused, see below.
2. Share > **Sur l'écran d'accueil**, open the new icon, then enter the password.
   The home screen app has its own session, so log in there, not in Safari.
3. Réglages > Général > Verrouillage auto > **Jamais**.

**Certificate refused:** iOS 9 does not know the current Let's Encrypt root. Get
`ISRG Root X1` from <https://letsencrypt.org/certificates/> on a recent device,
compare its SHA-256 fingerprint with the published one, send the file to the iPad
and install the profile. Use a certificate chain that ends at that root.

## Security

- Two separate secrets: the push token cannot read anything, and the iPad password
  cannot write anything.
- Failed logins are limited to 10 per 15 minutes. Changing the password logs out
  every device.
- To replace a secret, edit `.env` and run `docker compose up -d`.
- To erase the stored data, run `docker compose down -v`.

## Development

```sh
pip install -r requirements.txt pytest
python -m pytest
npx acorn@8 --ecma5 --silent app/static/dashboard.js   # must stay ES5
```
