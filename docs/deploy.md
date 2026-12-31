# Running and publishing Flinch

There are two things to run, and only one of them is for the public:

| | What it is | Who may reach it |
|---|---|---|
| **The website** | Plain files: every page, with the stored runs. It cannot start anything. | Anyone |
| **The lab** | The API and its database. It starts runs and uses your keys. It has no accounts. | Only your own computer |

## The whole lab on your computer

```sh
docker compose up --build
```

Open <http://localhost:5173>. The website finds the lab by itself. Stop with Ctrl+C, or with `docker compose down`,
which keeps your runs. `docker compose down --volumes` deletes them.

- **Real models.** Put your keys in `.env` (copy [.env.example](../.env.example)) and set
  `MAX_CALLS_PER_EXPERIMENT` above 0. Paid models cost money: the Lab shows the number of calls and asks again first.
  Keys are handed to the lab when it starts and are never part of an image.
- **Ollama** runs on your computer, not in the container, and is found there. On Linux it has to listen on more than
  127.0.0.1 for that (`OLLAMA_HOST`); see that your firewall then keeps others out.
- **The command line** works inside: `docker compose exec api python -m sylab.experiments status`
- **Other ports,** if 8000 or 5173 are taken: set `FLINCH_API_PORT` and `FLINCH_SITE_PORT`, and build again.

### Your data

Runs are kept in a Docker volume, apart from the `data/` folder that the lab uses without Docker. To move a
database, stop both labs first, so that nothing is still being written. **Copying replaces the file at the other
end.**

```sh
# From the container to the current folder
docker compose stop api
docker compose cp api:/app/data/echo.db ./copy.db

# From data/echo.db into the container
docker compose stop api
docker compose run --rm --no-deps -v ./data:/from:ro api python -c "import shutil; shutil.copyfile('/from/echo.db', '/app/data/echo.db')"
docker compose up --detach api
```

## Publishing the website

### Before you do

- [ ] **Look at what goes out.** `frontend/public/snapshot/` holds every reply of the runs in it, in full.
      [api.md](api.md#a-site-without-a-server) says how to write it again with other runs.
- [ ] **Links that people share.** GitHub shows a picture beside the repository's address if you upload
      `frontend/public/social.jpg` under Settings, General, Social preview. The website has the same picture when Vercel
      builds it, because a preview needs the full address of the site and Vercel tells it to the build.
- [ ] **Nothing else goes along.** The files hold no keys, no database and no hand labels.

### On Vercel

The website is at <https://flinch-lab.vercel.app>. For a copy of your own, [vercel.json](../vercel.json) holds the
settings, and there is one thing to choose:

1. On Vercel choose **Add New, Project** and import the repository. Leave the root directory at `./` and set
   **Application Preset** to **Other**. Vercel also finds the lab in `backend/` and suggests **Services**, which would
   try to put it online. Do not import `frontend` alone either: `vercel.json`, with the security headers, would not
   be read.
2. **Add no environment variables.** The website is plain files and never calls a model. A key there would be of no
   use, and one whose name starts with `VITE_` could be built into the files that everyone can read.
3. Deploy. From then on, every change to `main` is published. A better address can be added in the project under
   **Settings, Domains**. Let the old one redirect to it, and deploy again, because link previews hold the address.
4. In the project, open **Analytics** and **Speed Insights** and enable both, then deploy once more. The code for
   them is in the website already. **Observability** needs neither code nor a switch.

What is counted: which page, from which site and country, with what kind of device, and how fast it loaded. Search
terms are cut off first ([visits.ts](../frontend/src/shared/visits.ts)). Copies that Vercel did not build, such as the
containers, count nothing. On the free plan, counting pauses for a while after 50,000 page views in a month or 10,000
measurements of speed in 30 days. The website itself keeps running.

### Search engines

`frontend/public/google30cef70b5da2063a.html` proves to Google Search Console who owns the site. Leave it there, or the
proof is lost. A copy of your own needs its own file. The build on Vercel also writes `/sitemap.xml`, which has to be
submitted once in Google Search Console and in Bing Webmaster Tools. Bing can take over a site from Google, without a
second proof.

### As files

```sh
cd frontend
npm ci
npm run build
```

Upload the folder `frontend/dist`. Any host for static files will do, also in a subfolder, and it needs no rules for
redirects. With GitHub Pages, a private repository needs a paid plan.

### As a container

For a host that runs containers:

```sh
docker build --target site --tag flinch-site .
docker run --publish 8080:8080 flinch-site
```

It listens on port 8080, does not run as root and keeps nothing. It speaks plain HTTP, so HTTPS has to come from the
host or a proxy in front of it.

## Why the lab is not public

Whoever reaches it can start runs with your keys and read everything stored. So it refuses:

- requests that are not addressed to `localhost`, and changes asked for by other websites;
- to start on an open address. `compose.yaml` allows it with `--published-on-localhost`, because the line above it
  keeps the port on 127.0.0.1. **Never change one without the other.**

With `DEMO_MODE=true` anyone may read what is stored and nobody may change anything. The website does not use such a
server: opened anywhere but on `localhost`, it reads its own files. So this is only of use to your own programs.

## Checking the containers

```sh
python scripts/task.py docker
```

builds both images, runs a mock experiment in them, checks the refusals above and removes everything again. It has its
own ports and data and does not read `.env`.
