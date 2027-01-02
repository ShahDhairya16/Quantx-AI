# Deployment

One FastAPI process can serve both the API and the built website. MySQL or MariaDB runs beside it.

## Steps

1. **Database user.** Production refuses to start as `root`:

   ~~~sql
   CREATE USER 'quantx'@'localhost' IDENTIFIED BY 'choose-a-strong-password';
   GRANT ALL PRIVILEGES ON quantx_ai.* TO 'quantx'@'localhost';
   ~~~

2. **Settings** in `backend/.env`:

   ~~~
   QUANTX_ENV=production
   QUANTX_SERVE_FRONTEND=1
   QUANTX_ALLOWED_ORIGINS=https://your-site.example
   QUANTX_AUTH_SECRET=<python -c "import secrets; print(secrets.token_urlsafe(48))">
   MYSQL_USER=quantx
   MYSQL_PASSWORD=<the password above>
   TEJHQ_API_KEY=<your key>
   ~~~

3. **Build and prepare**:

   ~~~powershell
   cd frontend
   npm ci
   npm run build
   cd ..\backend
   python -m pip install -r requirements.txt
   python -m app.migrate
   python -m app.users you@example.com --name "Your Name"
   ~~~

4. **Run**, with exactly one worker, because runs and sign-in limits live in this process:

   ~~~powershell
   python -m uvicorn app.main:app --host 127.0.0.1 --port 8001 --workers 1 --proxy-headers
   ~~~

   Put a reverse proxy with HTTPS (Caddy, nginx or IIS) in front. Never expose port 8001 or MySQL to the internet.

5. **Check** `GET /api/v1/health`: `status` and `database` should both be `UP`.

## Keep it running

- Back up first, then update: `git pull`, `npm ci`, `npm run build`, `pip install -r requirements.txt`, `python -m app.migrate`, restart.
- Schedule `python -m app.arena.daily` at about 20:00 IST on weekdays if an AI season is active.
- Back up MySQL. AI decisions cannot be recreated.

## Before real users

- Overview and Paper Terminal still show sample data, and say so.
- Free NVIDIA access is for testing only, and free Gemini prompts may be used by Google. Use paid plans for a public service.
- Check that your TejHQ plan allows showing its data to other people.
- Publishing trading signals to the public in India can fall under SEBI rules. Get advice first.
