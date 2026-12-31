# Moving GainForest accounts to our own server

31 December 2026. A plan only: no account, key, address, server or setting was changed for it.

## Summary

**What we want.** The records and files of GainForest's people and organizations should sit on a server GainForest controls. Today they sit on Certified's server, certified.one. We already run a small server of our own, gainforest.id.

**The pick.** Move the accounts to gainforest.id, and let Certified keep running the sign-in. People would sign in with the same email and code as now, and keep their usernames and links. Before that, make our own copy of everything and add a spare key to the accounts.

**Why.**

- It puts the data on our server without asking communities to learn anything new. They sign in once more after the move.
- Only Certified can move these accounts today. Every one of the 250 we checked has a single key, and Certified holds it. So any move needs their help, and this one uses a tool they already have.
- The first step pays off even if nothing else happens. If certified.one disappeared tomorrow, we would have the data and a key to bring the accounts back.

**What it costs.** About €444 a year for a rented server with file storage, plus about $25 a year for a backup elsewhere. Using our own machine, bumi-0, saves the rent, but we do not know enough about it yet. People's time is not included.

**What it does not give us.** Certified would still control sign-in, hold a key to each account, and hold an admin password for our server. If their sign-in is down, nobody can sign in, though pages still load. That is the price of changing so little for communities.

**What can stop it.**

1. Certified has to say yes, and has to put certified.one behind its new sign-in service first. We have no date for that.
2. Ten accounts hold 89% of the files. Certified's tool cannot move them today, because it stops at 1,000 files. Without a change there, most of our data stays where it is.
3. Private data is not carried by the tool. Accounts that have any must wait.
4. Organizations post through Certified's group service. A move breaks its access to the account until Certified gives it a new password for the new address.

**The order.** Copy and spare key, then our server made ready, then a test account there and back, then the team, one willing community, small groups, and the ten large accounts last. Every step has a point where we stop, and a way back.

**If Certified says no,** we keep the copy, ask again for the spare key, and stay. We should not push people through a move on their own: they could lose their usernames, and organizations could not move at all.

---

# Detail

Marks used below: **Fact** has a source. **Guess** is my reading and needs a check. **Choice** is mine, and can be changed.

## 1. What there is today

| Fact | Source |
|---|---|
| 256 certified.one accounts hold `app.gainforest.*` records. They have 296,583 files (blobs), about 230 GB, give or take 46, from a sample of 60 | Ostrom's count, 31 Dec 2026 |
| My own count found 279 accounts under a slightly wider list of record kinds, 250 of them live | The Bluesky relay's `listReposByCollection` and plc.directory, 31 Dec 2026 |
| All 250 live accounts have one rotation key, the same one, Certified's (`did:key:zQ3shup9…`). A rotation key is what may change where an account lives | plc.directory, 31 Dec 2026 |
| Each also has an `atproto_kem` key, used for private data | plc.directory, 31 Dec 2026 |
| Ten accounts hold 89% of the files. The largest, `spc`, has 49,597. 86 have none | Ostrom's count |
| certified.one runs PDS 0.7.1, takes files up to 5 MB, and signs people in with ePDS 0.13.0 | Its own public endpoints, 31 Dec 2026 |
| gainforest.id runs PDS 0.6.4 with ePDS 0.12.0, takes files up to 100 MB, and has 57 repositories, 53 active | Its own public endpoints, 31 Dec 2026 |
| Bluesky's relay lists gainforest.id as `offline` | `getHostStatus` on relay1.us-east.bsky.network, 31 Dec 2026 |
| Certified's new sign-in service, Entryway, is at v0.5.1. It runs in front of their test server. certified.one still signs in the old way | `hypercerts-org/entryway`; public endpoints of dev.certified.app and certified.one |

**Original recordings are not part of this move.** Fact, read in code: the app sends the file as recorded straight to our own file store. The account gets a one-minute copy at 8 kHz, a picture of it, and a record with the original's address (`gainforest-app/docs/WRITES.md`, "Adding a recording"; `src/data/writes/original.ts`). The current app does the same with Cloudflare R2, and this repository copies those originals to an archive ([audio-archive](../audio-archive/README.md)). I did not open every old recording to see whether each has its original in the store.

### Organizations

- **Fact:** 26 live accounts name the group service (`groups.certified.app`) in their public identity document. The brief says 27. I could not find the one that differs.
- **Fact:** seven more have an organization record (`app.certified.actor.organization`) but do not name the service: `spc`, `1d9z8b`, `parque-das-tribos`, `1rh01z`, `15mzak`, `plqzxk` and `t0fl10`.
- **Guess:** some have neither. `soralo` and `1jvum2` are among the ten largest and show no public sign of being organizations.
- **How we would know:** only the group service's own list settles it. An account can be added by `group.import`, which changes nothing in public (`certified-group-service/src/api/group/import.ts`). So we ask Certified for the list, and move no account until it is marked "person" or "organization".

## 2. The choices

| | A. Our server behind Certified's sign-in | B. Everything ours | C. Stay, with a copy and a spare key |
|---|---|---|---|
| Where the data is | gainforest.id | gainforest.id | certified.one, and a copy with us |
| Who runs sign-in | Certified's Entryway | We do | Certified |
| Who runs groups | Certified | We do | Certified |
| Who can move an account later | Certified, and we with the spare key | We | Certified, and we with the spare key |
| People notice | One new sign-in, and a pause in saving | New sign-in, likely a new username, and a risk of a second empty account | Nothing |
| Needs Certified | Yes, for all of it | Yes, for organizations and usernames | Yes, for the key. The copy can be made without them |
| Main risk | Large accounts cannot move yet. Certified keeps admin rights over our server | We become the people who answer when nobody can sign in | certified.one stays the only live home |
| Rent a year | €444 + $25 | €444 + $25, plus email sending | $25 |

**Pick: A, with C first.** A meets the reason for moving. B would add control over sign-in, but we would have to run sign-in, email delivery and groups day and night, and communities would feel the change. C alone leaves the data on someone else's server.

**What A gives away.** Entryway needs our server's admin password to do its work (`entryway/docs/pds-registry.md`, "Stage and inspect the host" and "Rotate the outbound PDS admin password"). It also adds its own keys to each account on a server that joins, including the accounts already on gainforest.id ("What Entryway does with the key"). David should agree to that knowingly.

### Cost, at prices read on 31 December 2026

Sized for 300 GB of files. Prices are without tax.

| Server | A month | A year |
|---|---|---|
| **Hetzner**, CPX32 (4 cores, 8 GB, 160 GB disk) €30.49, and object storage up to 1 TB €6.49 | €36.98 | **€444** |
| DigitalOcean, 8 GB server $48, and storage $5 for 250 GiB plus $1 for 50 more | $54 | $648 |
| Railway, 300 GB volume $45, 2 GB memory $20, half a core $10 (outgoing traffic is $0.05 a GB on top) | $75 | $900 |
| bumi-0 | No new rent | Power, disk and repairs unknown |
| **Backup elsewhere**, Backblaze B2, 300 GB at $6.95 a TB | $2.09 | **$25** |

Sources: [Hetzner servers](https://www.hetzner.com/cloud/regular-performance), [Hetzner object storage](https://www.hetzner.com/storage/object-storage/), [DigitalOcean servers](https://www.digitalocean.com/pricing/droplets) and [storage](https://www.digitalocean.com/pricing/spaces-object-storage), [Railway](https://railway.com/pricing), [Backblaze](https://www.backblaze.com/cloud-storage/pricing).

Hetzner's page carried a note that a product was unavailable. Check stock before ordering. The email service for B is not priced.

**Choice: the rented server,** with bumi-0 as a place for a second copy. The PDS can keep its files in object storage (`PDS_BLOBSTORE_S3_*` settings), so the server's own disk only holds the databases. I found this in the PDS code; ePDS's guide describes only disk storage, so test it.

**Still open about bumi-0:** free disk, memory, backups, power and network when nobody is there, who is on call, and who holds gainforest.id's rotation key. If the answers are good, it can take the server's place and the plan stays the same.

## 3. Answers

### Who signs, and what if Certified says no

| Step | Who signs |
|---|---|
| Add our spare key | Certified, with its rotation key. Or a person alone, with a code from their email |
| Move an account under A | Entryway, with Certified's key |
| Move back under A | The same |
| Move an account after certified.one is gone | We, with the spare key and our copy |

- **People** could leave without Certified's help as long as certified.one runs. The standard server signs a move after the person enters an emailed code (`signPlcOperation`). It takes each person's time, and their username may not follow.
- **Organizations** could not. When the group service creates one, its email is usually a made-up one, `name@group.certified.one`, so no code arrives, and the service keeps only an app password (`src/api/group/register.ts`). An app password cannot sign a move.
- **If they refuse A,** we stop at C. **If they refuse the spare key as well,** we keep the copy, which is public data anyone may read, and David decides whether new accounts should start on gainforest.id.

**Which place the spare key gets.** Keys have an order, and for 72 hours a higher key can undo what a lower one did ([PLC specification](https://web.plc.directory/spec/v0.1/did-plc)). Choice: ours goes above Certified's. Certified's own script already puts an added key above the old one (`ePDS/scripts/rotate-plc-key.ts`). It expects the private half of both keys, so it needs a small change to take only our public key. We never hand over the private one. An account may have five keys. This makes two, and Entryway's two make four.

**Who holds it.** Two people, offline, in two places, and not in a password store that a server or a sim can read. This key can move any account that has it, so its use needs both people.

**On whose accounts.** Choice: organizations and our team first. Personal accounts only after the privacy text says so.

### Usernames

They stay, if Certified agrees. Entryway answers for usernames itself, whichever server the account is on, and its move keeps the username (`move-between-pds.mjs` passes the same handle to the new server).

Under B they would break. The standard server stops answering for a username once the account is switched off there (`well-known.ts` and `getAccount` in the PDS code). Certified would have to add a DNS entry for each of the names.

### No second empty account

- **Fact:** the current sign-in treats an email it does not know as a new person and offers a username (`ePDS/packages/auth-service/src/routes/complete.ts`). So someone whose account is on certified.one gets a second, empty account if they type their email at gainforest.id's own sign-in.
- **Fact:** Entryway looks an email up across all its servers, and lets the person choose if there are several accounts (`entryway/docs/architecture.md`).
- **Rule:** the app sends every email to one sign-in, always. Until gainforest.id has joined Entryway, no page offers its own email sign-in to people from certified.one.
- **Before joining:** list the emails that exist on both servers. Merge nothing. `bees-and-trees-uga` exists on both, as two separate accounts.
- **Emails never confirmed:** Entryway refuses the code sign-in for those after a server joins (`pds-registry.md`, "Email binding on import"). Count them on both servers and have people confirm first.
- **New people** land on whichever server Entryway puts first. An invite code can name a server. Ask Certified to send GainForest's new sign-ups to ours, or new data keeps arriving at certified.one.

### Members, roles and who wrote what

The group service keeps members, roles and authorship in its own database, under the organization's permanent ID. A move does not touch them.

What breaks is its access. It stores each organization's server address and an app password (`src/pds/agent.ts`). Entryway's move deletes app passwords and changes the address. I found no way in the service to replace the two for an existing group: `import` is for new ones, and removing the group deletes its members. **Certified has to add this before any organization moves.** The service's address stays named in the public document, because the move keeps other services (`src/plc/policy.ts`).

### Old links

- **Records** are addressed by the account's permanent ID (DID), which does not change. Follows, likes, comments and citations keep working.
- **Pages** such as `/account/spc.certified.one` work as long as the username stays.
- **Direct file links** starting `https://certified.one/xrpc/…getBlob` stop. The old server refuses them once the account is off. Search our apps, emails and stored records for them before the pilot.
- **Passkeys** belong to `www.gainforest.app` (`src/lib/passkeys.ts`), not to the account server, so they are not affected.

### Private data and KEM keys

- **Fact:** Entryway's move copies records and files. It does not copy Spaces data, and goes ahead anyway instead of refusing (`data-custody.md`, "Spaces limitation").
- **Fact:** the new server gives the account a new `atproto_kem` key.
- **Guess:** anything locked to the old key cannot be opened with the new one.
- **Rule:** before a move, ask the old server whether the account has any Space. If it does, the account waits until Certified's tool carries Spaces. We build no private feature on certified.one accounts until then, or we move first.

### The index, the relay and our own copy

- **Hyperindex** acts only on record changes. It ignores news about accounts and servers (`internal/jetstream/consumer.go`). A move changes no record and no address, so its rows stay as they are. New posts reach it only if the relay is reading gainforest.id.
- **The relay** calls gainforest.id `offline`. The content it has does match for all 53 active accounts, so this may be an old connection and not lost data. Fix it first: request a crawl, post a test record, and see it arrive in the index within a minute.
- **The planned Supabase copy** hides an account when the network says it was switched off, and shows it again only after reading it whole (`gainforest-app/spec/README.md`, `AccountGone`). If that copy is live by then, a moving account disappears from lists for a while. Move few at a time, and do not start the next group until the last one shows again.

### Uploads during a move

The old server stops taking writes when the move begins. The app says "saved" only once the server has the record, and otherwise keeps what was typed (`docs/WRITES.md`). Original recordings go to our store and do not notice. The browser keeps a recording's row but not its file, so the person may have to choose the file again.

I did not check how the Taina phone app behaves when an account is switched off. Test it in the pilot.

Tell each community the hour beforehand, and avoid the hours when they upload.

### Going slowly

The map job was refused by certified.one after twenty files with half a second between groups (`src/data/map/files.ts`).

- **Best:** Certified hands us a copy of the files directly.
- **Otherwise:** one file a second, one at a time, from one address, stopping for as long as the server says. 296,583 files take at least 3.4 days at that speed.
- **On our side:** the standard server takes 1,000 files a day for each account (`uploadBlob.ts`). At that pace `spc` would take 50 days. Our server must let Entryway's address through (`PDS_RATE_LIMIT_BYPASS_IPS`).

### When a server is down

| Down | What happens | What we do |
|---|---|---|
| certified.one, before a move | As today: no sign-in, no saving, some pages empty | Wait. If it is gone for good, use the spare key and our copy |
| certified.one, during a move | The account stays switched off | Entryway tries again by itself. Start no other move |
| Entryway, after the move | Nobody signs in. Pages and files still load | Wait. Certified's to fix |
| Our server, during a move | The same as above for that account | Restart it. If the disk is lost, restore, then let the move go on |
| Our server, after the move | Those accounts cannot be read or saved to | Restore from backup within 4 hours. That is the target the restore test has to meet |

## 4. What Certified's tool can and cannot do

This is Entryway's "Move one account to another host" (`pds-registry.md`, and `src/features/pds-migration/move-between-pds.mjs`), at commit ea6f641.

1. It switches the account off on the old server.
2. It copies the records and all files into its own database.
3. It changes the public directory to name the new server.
4. It creates the account there, sends the records, then the files one by one.
5. It switches the account on.

What follows from that:

- **The account is off for the whole copy.** Fine for minutes, not for the ten large ones.
- **It stops at 1,000 files or 256 MB.** Both limits can be raised. The file count is checked before anything happens. The size is only noticed after the account is off, so we measure it ourselves first.
- **The files pass through its database** as text, about a third larger than the files. At `spc`'s size that is roughly 50 GB (guess, from the average file size).
- **It cannot be called off after step 3.** It has to finish, and then we move the account back.
- **Files already on our server are sent again.** So copying ahead does not shorten the pause today.

**For the large accounts we need a "copy first" move:** copy while the account is open, switch it off, copy what changed, compare, then change the directory. Section 6 gives the rules it has to keep. If Certified will not build it, the choices are a planned pause of many hours for each of the ten, or leaving them where they are.

## 5. The order

Dates are left out, because the third step is Certified's to date.

| Step | What | Go on when | Stop when | Way back |
|---|---|---|---|---|
| **1. Copy and spare key** | Copy records and files to two places. Certified adds our key to one test account, then the team, then organizations | Ten accounts restored from the copy match, record for record. The key is seen in the public directory | certified.one refuses us twice in a day. A restored account differs | Delete the copy. The key's holders can remove it |
| **2. Our server ready** | Rented server, PDS 0.7.1, files in object storage, a backup every night elsewhere, alerts, two people on call | gainforest.id's 53 active accounts work there for 14 days. A restore on an empty machine took under 4 hours. The relay reads it | A restore fails | Point the address back to the old machine, after copying what was added |
| **3. Certified switches certified.one to Entryway** | Theirs. We test our sign-in against dev.certified.app | 14 days without a sign-in problem for our people | People cannot sign in | Theirs |
| **4. gainforest.id joins Entryway** | Account list exported, keys added, our sign-in page switched to theirs | Everyone on gainforest.id can sign in. No email leads to a new account | One person ends up with a second account | Before the switch: cancel. After it: ask Certified how, and rehearse it on their test server first |
| **5. Pilot** | See below | See below | See below | Move the account back |
| **6. Close** | 90 days after the last move, agree what happens to the old copies | No open problem. Backups cover all accounts | Any account still has an open problem | None after this |

**The copy follows deletions.** Whatever a person deletes leaves our copy within 30 days (choice). It holds public data only.

### The pilot

| Who | Must be true before |
|---|---|
| **A test account,** there and back twice | Steps 1 to 4 done. It has records, files, a deleted record, a like from another account and no Space |
| **A test organization,** there and back | Certified can give the group service its new address and password |
| **The team,** 5 accounts | Both test accounts came back equal: same number of records, same files, same username, same permanent ID, our key still there |
| **One willing community,** under 1,000 files and 256 MB | 7 quiet days with the team. Someone from the community said yes, and knows whom to message. The privacy text is live |
| **Groups of 5, then 20 a day** | 14 quiet days. The last group shows in the index and in the app |
| **The ten large ones,** one at a time | "Copy first" works, tested with 50,000 files |

**Stop at once** if a record or file is missing, an account is on at both servers, someone gets a second account, or an account stays off for over an hour.

**After each move, check** the public directory, the counts of records and files, ten random files byte for byte, one sign-in, one post seen in the index, and for organizations one post by a member.

**It worked when** all accounts we meant to move are on gainforest.id, no record or file was lost, nobody has a second account, and no small account was off for more than 15 minutes.

### What changes in our code

| Where | Change |
|---|---|
| `gainforest-app` `src/data/map/files.ts`, `serverNamed` | It takes the server from the username, so `ana.certified.one` always means certified.one. After a move that is wrong. Read it from the identity document |
| `src/lib/env.ts`, `EMAIL_SERVER` | Entryway's address |
| `src/features/members/queries.ts` and `mutations.ts`, `src/data/writes/start.ts` | They take "home" from `EMAIL_SERVER`. Check that they still mean usernames under certified.one |
| `src/data/oauth/writer.ts` | Nothing, while Certified keeps the group service |
| `gainforest-atproto-auth` | `AUTH_EPDS_PROVIDERS` to Entryway's address. `DEFAULT_PDS_DOMAIN` stays |
| gainforest.id | `EPDS_MODE=entryway`, the `PDS_ENTRYWAY_*` settings, `PDS_ACCEPTING_REPO_IMPORTS`, `PDS_RATE_LIMIT_BYPASS_IPS` |
| `audio-archive` | `AUDIO_ARCHIVE_PDS_HOSTS` must list gainforest.id. Its README says the deployment does |

The app keeps an account's server for ten minutes (`src/data/identity.ts`), so pages may ask the old server for that long.

### Privacy wording

**Yes, new wording is needed,** in all five languages. "Your data" says posts are on "a server run by Certified" and names certified.one, and the page on deleting an account sends people to Certified (`src/features/legal/documents`). The copy and the spare key in step 1 also need a sentence before they cover personal accounts. No text is drafted here. David approves it.

## 6. The model

[spec/AccountMove.tla](spec/AccountMove.tla) describes one account moving and coming back, while people add and delete, directory changes arrive late or get lost, a copy misses a file, and somebody asks to go back at any moment. TLC looks at every order in which that can happen.

| It checks | In plain words |
|---|---|
| `OneActive`, `ActiveIsHome` | Never on at two servers. Only the server the directory names takes uploads |
| `NothingLost` | What someone was told is saved is at the account's home |
| `DeletedStaysGone` | What someone deleted does not come back |
| `EveryUploadLands` | Every upload is taken in the end |
| `WayBack` | Asked before the move is closed, the account ends up back and on |
| `NeverStuck` | It is never left switched off |

**Result: no error,** in 3,556 distinct states. A larger run, with three uploads, two deletions, two bad copies and two lost messages, also passed, in 50,520 states (`AccountMove.large.cfg`). One worker, 900 MB.

Each rule was then switched off, and TLC found the harm every time:

| Without this rule | What happens |
|---|---|
| Switch the old server off before the last copy | It still takes uploads after the directory names the new one |
| Compare before changing the directory | A file the copy missed is lost |
| The last copy also removes what was deleted | A deleted post comes back |
| Settle a sent change before calling the move off | The old server is on again, then the late change arrives |
| Once called off, do not send the change again | The move can go round forever. My first version had this fault |
| Going back copies what was added since | New uploads are lost |
| Keep the old copy until the move is closed | There is no way back |

**What it does not show.** Certified's tool changes the directory before the new server has the data, relying on the copy in its own database. The model describes the order we want for large accounts, not that one. It has no organizations, Spaces or sign-in. To run it: `JAVA=… TLA_JAR=… spec/check.sh`, with TLA+ tools 1.7.4.

## 7. Still open

**For Certified, in this order**

1. Will you add a GainForest spare key above yours on these accounts, and give us one copy of their records and files, or a speed we may read at?
2. When does certified.one move behind Entryway, and will you take gainforest.id as a server in it? What access to it do you need?
3. Do moved accounts keep `name.certified.one` for good?
4. Can Entryway copy a large account while it stays open, up to 50,000 files and 40 GB? When will it carry Spaces data?
5. Which of these accounts are organizations in the group service, and can the service take a new address and password for one while keeping its members, roles and history?
6. Will you keep old copies for 90 days, move an account back when we ask, and let our accounts and server leave Entryway later?

**For Karma**

- bumi-0's free disk, memory, backups, power and network, and who is on call.
- Where gainforest.id runs now, where its files are, and when a restore was last tried.
- Who holds gainforest.id's rotation key.
- Why the relay calls it offline.

**For David**

- A, with Certified keeping sign-in, a key and admin access to our server.
- A rented server, or bumi-0.
- Our key on personal accounts too, or only on organizations.
- Which two people hold it.
- The pilot community, and the privacy text.

**Not verified**

- The date of Certified's switch, and whether they agree to anything here.
- The full list of organizations, and which accounts have private data or unconfirmed emails. None of it is public.
- Which accounts, beyond the ten, are over 1,000 files or 256 MB. Ostrom's count can answer the first.
- Whether our key survives Entryway's move. The code suggests it does. The test account will show it.
- Entryway's move was read, not run.
- How the Taina phone app behaves during a move.
- gainforest.id's real state behind its public address.

## Not part of this

Our own sign-in, our own group service, accounts on climateai.org, private features, and moving original recordings.
