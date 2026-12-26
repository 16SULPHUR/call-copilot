# Reading guide 12: online, on one small server

The app runs at **https://copilot.ankit.ninja**, on your own AWS account in Mumbai. Your laptop can be off.

**An example.** Somebody in Pune opens the address and clicks "Try the demo". Their browser loads the screens from our
server, asks the same server for a demo, and keeps one connection open for the live call. The server asks Gemini to fill
in the form. Nothing goes through your laptop.

## The whole trip

```
 browser ── https ──> nginx ──┬──> the files of the screens     /srv/call-copilot/screens
                              │
                              └──> /api/ ──> the backend ──┬──> PostgreSQL, on the same server
                                                           └──> Gemini, Shopify, HubSpot, Zoho Desk
```

Everything is in the folder [hosting/](../hosting/). Read it in this order:

| File | What it does | When it runs |
|---|---|---|
| [create.sh](../hosting/create.sh) | Asks AWS for the server, its address and the firewall | Once, on your laptop |
| [server-setup.sh](../hosting/server-setup.sh) | Installs PostgreSQL, Python and nginx, and makes the passwords | Once, on the server, by itself |
| [deploy.sh](../hosting/deploy.sh) | Sends a new version, the keys, and gets the certificate | Every time something changes |
| [http.conf](../hosting/http.conf), [site.conf](../hosting/site.conf) | Tell nginx who gets what | On the server, all the time |
| [names.sh](../hosting/names.sh) | What our things on AWS are called | Used by the first and third |

## Why it is built like this

| Question | Answer |
|---|---|
| Why one server for everything? | It is by far the cheapest. AWS's own database service alone costs more than the whole server |
| Why not CloudFront, AWS's network for websites? | AWS doesn't allow it for this account until their support has verified it. With one server we don't need it either |
| Why one address for screens and backend? | Browsers only send the sign-in cookie to the same website. It also means one certificate and one DNS line |
| Why do the screens not know the address? | [.env.production](../frontend/.env.production) says `/`, which means "where this page came from". So the same files work under any name |

## What it costs

Prices of AWS for Mumbai in December 2026, before tax, for a month:

| Part | Price |
|---|---|
| Server `t4g.micro`, 1 GB of memory | $4.09 |
| The address on the internet | $3.65 |
| Disk, 10 GB | $0.91 |
| **Together** | **$8.65** |

The certificate from Let's Encrypt is free. The credits of the free AWS plan pay for this.

**Mind the date.** The free plan ends on 4 March 2027, or earlier if the credits are used up. AWS then closes the
account, and the site is gone. To keep it, change to the paid plan before that, on the Billing page.

## How it is protected

- **Two doors for everybody:** 443 for the site, and 80, which only sends people on to 443.
- **One door for us:** 22, for maintenance. It is open only to your present home address, and only with the key file in
  `.local/aws/`. `deploy.sh` moves it when your address changes. Keep a copy of that file.
- **PostgreSQL and the backend listen only to the server itself.** Nobody can reach them from outside.
- **The backend runs as a user who may do almost nothing,** not even change its own program.
- **Keys lie in two files that only the server's admin can read.** The database password and the secret key were made on
  the server, and nobody has seen them. They are different from the ones on your laptop.
- **nginx writes down the visitor's address itself.** A visitor who claims to be somebody else, to get more demos,
  isn't believed.

- **The logs contain visitors' internet addresses,** but no phone numbers, conversations or keys. Old lines are deleted
  when the log reaches 200 MB.

The AWS user `call-copilot-deploy` needs only two permissions for the commands below: `AmazonEC2FullAccess` and
`SignInLocalDevelopmentAccess`.

## Commands

Sign in first. It lasts up to 12 hours:

```powershell
aws login --profile call-copilot --region ap-south-1
```

Then in Git Bash, from the project folder:

| Command | What it does |
|---|---|
| `bash hosting/deploy.sh` | Puts the last commit online. If the new backend doesn't start, the one before comes back |
| `bash hosting/deploy.sh keys` | Sends the keys from `backend/.env` again |
| `bash hosting/deploy.sh admin` | Makes an account for you. It asks for a password, which you type yourself |
| `bash hosting/deploy.sh admin --company internet` | The same for Sandbox Fibre |
| `bash hosting/deploy.sh log` | Shows what the backend wrote down |
| `bash hosting/deploy.sh update` | Installs security updates and restarts the server. Do this about once a month |

## Good to know

- **Online and laptop are two separate worlds.** Accounts, calls and settings aren't shared. Shopify, HubSpot
  and Zoho Desk are, because both use the same test accounts. So don't run `reset` on the laptop while somebody tries the demo: it
  refills the Shopify store.
- **They share one free Gemini key,** and with it the daily limit.
- **There is no backup.** The data online is made up. With real customers, a daily copy outside the server comes first.
- **A new version means a few seconds of pause.** Running calls stop. For more than a demo you would run two backends,
  and then the news between them has to go through Redis. See `calls/updates.py`.
