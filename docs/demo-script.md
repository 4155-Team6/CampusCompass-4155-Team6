# Campus Compass: demo script

About 12 minutes at a steady pace. The live site is https://campus-compass-hz5d.onrender.com. Every
sign-in below is a fictional seeded student with the password `CampusCompass9!` (also shown on the
login page). The seed is described in [`demo-data-expansion.md`](demo-data-expansion.md), the settings
in [`setup.md`](setup.md).

## The day before

1. **Back up the database** (see "Backup" below). Do it before you change anything.
2. **Create an admin account** if there is not one. The free web service may have no Shell tab, so run
   it from your machine against the deployed database (Render dashboard → the database → **Connect** →
   **External Database URL**):
   `DATABASE_URL="<external database url>" python manage.py createsuperuser`.
   The seeded students cannot open `/admin/`.
3. **Check email.** Open the admin Outbox (`/admin/resources/emaillog/`). If `EMAIL_PROVIDER` is not set
   on Render, nothing is sent; the Outbox still lists every email the app would have sent, which is
   enough to show. If it is `brevo`, send yourself one:
   `DATABASE_URL="<external database url>" EMAIL_PROVIDER=brevo BREVO_API_KEY=<key> DEFAULT_FROM_EMAIL=<sender> python manage.py send_test_email you@example.com`
   (or trigger a password reset for your own address on the live site and watch the Outbox).
4. **Check the scheduled jobs.** In Render, open the cron service `campus-compass-scheduled-jobs` and
   confirm the last runs are green (a red run means the email variables are missing on the cron
   service; see "Deployment on Render" in the README). Parking numbers only move while it runs.
5. **Set the tutorial video**, if it is recorded: set `TUTORIAL_VIDEO_ID` on the web service and
   redeploy. Without it the home page says "Video tutorial coming soon".

## The hour before

1. **Warm Render.** The free web service sleeps when idle, and the first request after a quiet spell is
   slow. Wake it and watch until it answers quickly:

   ```bash
   curl -s -o /dev/null -w "%{http_code} in %{time_total}s\n" https://campus-compass-hz5d.onrender.com/
   ```

   Then open `/map/` once in the browser you will present from.
2. **Roll the demo dates** so the events, showtimes and crowd levels are current. The simplest way is
   **Manual Deploy → Deploy latest commit** on the web service: `build.sh` runs `roll_demo_dates` (and
   the seed) every time. Or run it against the deployed database from your machine:

   ```bash
   DATABASE_URL="<external database url>" python manage.py roll_demo_dates
   ```

   With `DEMO_MODE=True` the first request each day does it for you. `--dry-run` shows what would move.
3. **Sign in** as the students below in separate browser windows (one normal, one private) so you can
   switch without logging out. Keep an admin window signed in.
4. Have a phone or a narrow window ready for the PWA step.

## The demo

**1. Home and the map (2 min).** Start on the home page (hero, what it does, the About link). Open
**Open the campus map**. Show the pins, the category chips and the search; search "Atkins" and open the
building: the open-now status, the tabs, a tip, the crowd dot. Point out that parking figures say
**simulated** everywhere.

**2. Near Me (1 min).** Press **Near me**. If the browser blocks location, pick a building instead.
Show the ranked list and open one resource to see the inputs behind its rank. For the code side, run
`python manage.py rank_nearby Atkins --category Food --limit 5` to print each score's inputs.

**3. Tips and crowd levels (1 min).** Signed in as `test-0006`, post a **Busy** tip on a resource. Show
the crowd dot change and the **Not full** filter hide that place.

**4. Clubs, invites and announcements (2 min).** Signed in as `test-0001` (President of Charlotte
Robotics Club): open the club, its **Manage** tab, **Invite** `test-0006`, and post a members-only
announcement. In the other window, as `test-0006`, show the invite in the bell, accept it, and open the
announcement. Then open the club signed out (or in a private window): the announcement is not shown.

**5. Events and the calendar feed (1 min).** As `test-0006`, register for an upcoming event, then open
**Profile → Notifications and email**, press **Create calendar link** and show the subscribe links.

**6. Study rooms and the host flow (3 min).** The seeded `test-0001` to `test-0003` already hold demo
bookings, so use `test-0004` and `test-0005` for this part.
1. As `test-0004`, open **Atkins → Study rooms**, pick a room and two slots in a row, and book. The
   booking is a study session and `test-0004` is its **host**; it appears under **My study rooms**.
2. As `test-0005` (the other window), open the same building and room: the booked slot shows the
   session's title and "1 of N". **Join** it.
3. Back as `test-0004`, **Leave** the session. `test-0005` is told they are now the host, the slot stays
   taken, and **My study rooms** now lists the booking for `test-0005`.
4. Optional: as the new host, **Move** the booking to another slot, then **Cancel** it; the slot is free
   again at once.
Remind the audience that the rooms are labelled demos: Campus Compass does not connect to the library's
reservation system.

**7. Suspension (1 min).** In the admin window open **Account suspensions** → **Add**, pick `test-0010`,
add a reason and save. In another window, `test-0010` is signed out on their next click and sees the suspended page. Back in
the admin, select the suspension and run **Lift the selected suspensions**; sign-in works again. If the
student leads a club, the club's other leaders get a notice (not the reason).

**8. The Outbox (30 s).** Open `/admin/resources/emaillog/`: the suspension notice, the club invite and
the registration emails are listed with their status, and failures show the provider's answer.

**9. PWA (30 s).** On a phone (or Chrome's install icon) install the app to the home screen. Switch the
network off and open it: the offline page appears.

**Close.** Say what is honest: parking is simulated, rooms are demos, email is capped at 300 a day, and the
free web service sleeps. The full list is "Known limitations" in the README.

## If something goes wrong

- **The site is slow or shows a Render page.** It is waking up; wait a minute and reload.
- **The events or crowd levels look old.** Redeploy, or run `roll_demo_dates` as in "The hour before".
- **A booking is refused.** A student holds at most three active bookings; use `test-0004` or higher.
- **No email arrives.** Show it in the Outbox instead (step 8). With `EMAIL_VERIFICATION_REQUIRED=false`
  on the web service nobody is held back by an unconfirmed address.
- **The map is blank.** Leaflet needs the internet for its tiles; the plain place list at `/map/` works
  without JavaScript.

## Backup

Back up the database before a demo, and before anything risky. A dump contains every student's data and
the Outbox (which includes working confirmation and reset links), so keep it private and do not commit it.

```bash
# Render dashboard → the database campus-compass-db → Connect → External Database URL
pg_dump "<external database url>" --format=custom --file=campus_compass_$(date +%Y%m%d).dump
```

To restore it into an empty database (this replaces what is there):

```bash
pg_restore --clean --if-exists --no-owner --dbname="<external database url>" campus_compass_YYYYMMDD.dump
```

The paid Render database also keeps its own backups (check the database's **Recovery** page in the dashboard). A
database restored from a dump needs no migration; redeploying runs `seed_demo --full`, which tops the demo
data back up without duplicating it.
