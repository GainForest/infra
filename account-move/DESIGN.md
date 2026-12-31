# Moving GainForest accounts to our own server

31 December 2026, second version. A plan only: no account, key, address, server or setting was changed for it.

## Summary

**What we want.** The records and files of GainForest's people and organizations should sit on a server GainForest controls. Today they sit on Certified's server, certified.one. We already run a small server of our own, gainforest.id.

**What we found.** Almost all the data is in a few accounts. Twenty of 256 accounts hold 98% of the files. The other 236 hold 2%, and 86 of those have no files at all. So we do not have to move everybody to have our data on our own server.

**The pick.**

1. **Now:** make our own copy of everything, and add a spare key to the accounts.
2. **Next:** move the large organizations to gainforest.id, one at a time. Their members keep signing in with their own accounts, as today.
3. **Later, or never:** move the small accounts, once Certified's new sign-in service is ready for it. They stay where they are until then.

**Why not move everybody behind Certified's new sign-in now?** That was the first idea, and it is the gentlest one for people. It cannot be done today. The service does not support private data yet, which we want on gainforest.id. It refuses accounts with more than 1,000 files. It has no tested way to take in a server like ours. Certified is working on the first of these.

**What it costs.** About €444 a year for a rented server with file storage, and about $25 a year for a backup elsewhere. If the small accounts move later, they need a second, smaller server for about €204 a year. People's time is not included.

**The biggest trap.** Organizations post through Certified's group service, which signs in to the organization's account with a stored password. After a move that password no longer works, and the service has no way to change it. Members would see their posts refused. Certified has to fix this before the first organization moves.

**What we need from Certified.** Each account has one key, and Certified holds it. So nothing moves without them at first. Once our spare key is in place, we can sign the moves ourselves, but we still need their help with the group service and usernames.

**If Certified says no,** we keep our copy, which is public data, and stay. We ask again for the spare key.

---

# Detail

**Fact** has a source. **Guess** is my reading and needs a check. **Choice** is mine, and can be changed.

Code was read at these commits: `hypercerts-org/hypercerts-entryway` ea6f641 ("Entryway"), `hypercerts-org/ePDS` 1aa5fe3, `hypercerts-org/certified-group-service` f5a51e3, `GainForest/gainforest-app` 75cb93b, and `bluesky-social/atproto` on main ("the standard server").

## 1. What there is today

| Fact | Source |
|---|---|
| 256 certified.one accounts hold `app.gainforest.*` records, with 296,583 files (blobs), about 230 GB, give or take 46, from a sample of 60 | Ostrom's count, 31 Dec 2026 |
| 20 accounts have more than 1,000 files. Together they hold 291,335, or 98% | Ostrom's count. My own check, one `listBlobs` request for each of 250 live accounts, also found 20 with 1,000 or more |
| About 24 accounts are probably over 256 MB | Ostrom's estimate |
| All 250 live accounts I found have one rotation key, the same one, Certified's (`did:key:zQ3shup9…`). A rotation key is what may change where an account lives | plc.directory, 31 Dec 2026 |
| certified.one runs PDS 0.7.1 with Spaces keys published for 15,342 of 15,345 accounts. It takes files up to 5 MB, and signs people in with ePDS 0.13.0 | Its own public endpoints, 31 Dec 2026 |
| gainforest.id runs PDS 0.6.4 with ePDS 0.12.0, takes files up to 100 MB, and has 57 repositories, 53 active | Its own public endpoints, 31 Dec 2026 |
| Bluesky's relay lists gainforest.id as `offline` | `getHostStatus` on relay1.us-east.bsky.network, 31 Dec 2026 |
| Entryway v0.5.1 runs in front of Certified's test server. certified.one still signs in the old way | GitHub releases; public endpoints of dev.certified.app and certified.one |

**Original recordings are not part of this move.** The app sends the file as recorded straight to our own file store. The account gets a one-minute copy at 8 kHz, a picture of it, and a record with the original's address (`gainforest-app/docs/WRITES.md`, "Adding a recording"; `src/data/writes/original.ts`). This repository copies those originals to an archive ([audio-archive](../audio-archive/README.md)). I did not check every old recording.

### The 20 large accounts

| Kind | Accounts | Files |
|---|---|---|
| **Name the group service** in public | 9: `red-panda-conserva`, `parque-das-tr-evus`, `bees-and-trees-uga`, `kslh-aceh`, `jaga-alam-mangkai`, `gainforest`, `saving-planet`, `eebon-lab`, `gestion-ambiental` | At least 45% of all. I have exact counts for the first six |
| **Have an organization record,** but do not name the service | 4: `spc`, `1d9z8b`, `parque-das-tribos`, `plqzxk` | `spc` alone is 17% |
| **Neither** | 7, with `soralo` (14%) and `1jvum2` (10%) | |

**How many organizations are there?** 34 accounts have an `app.certified.actor.organization` record, and seven of those do not name the service: the four above, `t0fl10`, `1rh01z` and `15mzak`. That is a floor, not the answer. An account can join the group service through `group.import`, which changes nothing in public (`docs/design/group-import.md`). Only the service's own list settles it. No account moves until it is marked "person" or "organization".

## 2. The choices

| | A. Behind Certified's Entryway | B. Everything ours | C. Copy and spare key only | **D. Large organizations to gainforest.id** |
|---|---|---|---|---|
| Data on our server | All, once large accounts can move | All | A copy | At least 45% of files at first, up to 98% |
| Possible today | No | Yes, with much work | Yes, with Certified's signature | Yes, once the group service can change a password |
| People notice | One new sign-in | New sign-in, likely a new username | Nothing | Nothing. Their organization cannot post for some minutes |
| Private data on gainforest.id | Not yet | Yes | Yes | Yes |
| Who runs sign-in | Certified | We, day and night | Certified | Certified for people. We for the few accounts that move and sign in themselves |
| Who can move an account later | Certified, and we with the spare key | We | Certified, and we with the spare key | We |
| Rent a year | €444 + $25 | €444 + $25, plus email | $25 | €444 + $25 |

**Pick: C now, then D. A later for the small accounts, if its conditions are met.**

D works because organizations do not sign in. Members use their own accounts, and the group service posts for them. The service accepts organizations on any server: "An imported account may live on a PDS other than config.groupPdsUrl" (`src/api/group/import.ts`).

B is a poor trade. We would run sign-in, email and groups for 236 accounts that hold 2% of the files.

### Cost, at prices read on 31 December 2026

Sized for 300 GB of files, without tax.

| Server | A month | A year |
|---|---|---|
| **Hetzner**, CPX32 (4 cores, 8 GB, 160 GB disk) €30.49, and object storage up to 1 TB €6.49 | €36.98 | **€444** |
| DigitalOcean, 8 GB server $48, and storage $5 for 250 GiB plus $1 for 50 more | $54 | $648 |
| Railway, 300 GB volume $45, 2 GB memory $20, half a core $10 (outgoing traffic is $0.05 a GB on top) | $75 | $900 |
| bumi-0 | No new rent | Power, disk and repairs unknown |
| **Backup elsewhere**, Backblaze B2, 300 GB at $6.95 a TB | $2.09 | **$25** |
| Later, a server for the small accounts: Hetzner CPX22 (2 cores, 4 GB, 80 GB disk) | €16.99 | €204 |

Sources: [Hetzner servers](https://www.hetzner.com/cloud/regular-performance), [Hetzner object storage](https://www.hetzner.com/storage/object-storage/), [DigitalOcean servers](https://www.digitalocean.com/pricing/droplets) and [storage](https://www.digitalocean.com/pricing/spaces-object-storage), [Railway](https://railway.com/pricing), [Backblaze](https://www.backblaze.com/cloud-storage/pricing). Hetzner's page carried a note that a product was unavailable, so check stock.

**Choice: the rented server,** with bumi-0 for a second copy. The standard server can keep files in object storage (`PDS_BLOBSTORE_S3_*`). ePDS's guide describes only disk storage, so test it.

**Still open about bumi-0:** free disk, memory, backups, power and network when nobody is there, who is on call, and who holds gainforest.id's rotation key. If the answers are good, it can take the server's place.

## 3. Why A is not possible today

### Private data (Spaces)

- **Fact:** "Spaces (permissioned data) is not yet supported behind Entryway." A move goes ahead without copying them (`docs/data-custody.md`, "Spaces limitation").
- **So gainforest.id cannot join Entryway now.** It is where we want Spaces.
- **Could Spaces live on a separate server that stays outside?** Yes, for accounts that live on that server: sims, the accounts that own our spaces, and moved organizations. No, for people. Each person's private records are written on their own account's server, and that server has to support Spaces.
- **This matters even if we move nobody.** When Certified puts certified.one behind Entryway, people there may lose Spaces until support is in. Private uploads and the private data for the Data Council grant depend on it.
- **It is being built.** A chain of pull requests opened on 25 December adds it, and none is merged: [#277](https://github.com/hypercerts-org/hypercerts-entryway/pull/277) (use), [#279](https://github.com/hypercerts-org/hypercerts-entryway/pull/279) and [#281](https://github.com/hypercerts-org/hypercerts-entryway/pull/281) (moves carry Spaces), [#282](https://github.com/hypercerts-org/hypercerts-entryway/pull/282) (upgrade), [#283](https://github.com/hypercerts-org/hypercerts-entryway/pull/283) (leaving and returning). Their descriptions report passing tests. I read the descriptions, not all the code.

### Size

- **Fact:** a move takes at most 1,000 files and 256 MB, "for every managed move". Only whoever runs Entryway can raise the limits (`docs/pds-registry.md`, "What can be moved").
- **Fact:** the account is switched off first, and all files pass through Entryway's own database. The file count is checked before anything happens. The size is only noticed after the account is off.

### Taking in our server

| | gainforest.id with its 57 repositories | A new, empty server |
|---|---|---|
| Supported | Written for the unmodified standard server. Converting an ePDS is still open as TECH-697, and "whole-PDS conversion qualification remains unfinished" | Yes, a documented path |
| If it goes wrong | 53 active accounts are affected. A partial import cannot be cancelled | Nobody is on it |
| Keys | Entryway adds its two keys to every account there | Only accounts that move are touched |
| Spaces | Lost until supported | gainforest.id keeps them |
| Way out | Every account has to leave first | Remove it while it is empty |

**Choice: a new, empty server for A,** with a host name of its own. ePDS has a mode for it, `EPDS_MODE=entryway`, which runs the standard server without ePDS's sign-in (`docs/configuration.md`). The mode does not bring existing accounts in. gainforest.id stays outside.

### Who may start a move

- **Fact:** an operator can move accounts only between servers they hold both of. Otherwise it takes a fleet administrator, which is Certified (`pds-registry.md`, "Roles").
- We should not ask for operator rights over certified.one. They would reach all of its 15,000 accounts.
- So Certified starts each move, from a list we give them.
- **Fact:** the owner is not asked, Entryway signs, and every session ends. So asking the owner is our job, before the account goes on the list.

### What must change before A

1. The Spaces pull requests are merged, released, and running in front of certified.one.
2. Certified runs Entryway in production, with 30 quiet days.
3. A new, empty server of ours has joined, and a test account with a private record went there and back.
4. The group service can take a new password.
5. Our spare key is still in first place after a test move.

If any of these is missing, the small accounts stay. Little is lost, because they hold 2% of the files and our copy covers them.

## 4. The large accounts

| Way | How long the account is off | What speaks against it | Works for |
|---|---|---|---|
| **Certified raises its limits** | The whole copy. Hours for the largest (guess) | Files are kept as text in Entryway's database, a third larger: about 50 GB for `spc`. I found no code that deletes them. After each file it writes the full list of files again, so the work grows with the square of the count. No test at this size found | A only |
| **A signed move, with files copied over days before** | Minutes, for what changed at the end | A script and care for each account. Needs a one-time password for the account | D. This is the usual way accounts change servers |
| **Certified copies its storage to ours** | None by itself | Files alone are not an account. The server has to be told of each one through `uploadBlob`, or it does not serve it | Only as the source for the way above |

**Pick: the signed move, fed from a storage copy if Certified can give one.** It saves reading 230 GB through their public address. If they cannot, we read slowly (section 6).

**Presigned downloads** matter only for the first way: Entryway follows no redirect to storage, and would stop half-way. certified.one answered a file directly, without a redirect, when I asked for one on 31 December.

### The order for one account

This is the order the model in section 9 checks.

1. **Ready.** Our spare key is on the account. A DNS entry keeps its username (section 5). Certified has set a one-time password, and the group service can take new details.
2. **Create** the account on gainforest.id, switched off, with a token from the old server. Old and new exist, and only the old one is on.
3. **Copy the records, then the files,** over days, while people go on using the old one.
4. **Switch the old one off.** From here nothing can be saved.
5. **Copy again:** the records, with what was deleted since, and the missing files. The standard server takes a second import and applies only the difference (`importRepo.ts`).
6. **Compare** the number of records, every file by its fingerprint, and the list the server says is missing. Any difference: back to 5.
7. **Change the public directory** with our key. Wait until it shows the change.
8. **Switch the new one on.** The old one stays off, and is kept.
9. **Give the group service** the new address and password. One member posts.

**Keep the group entry.** The server's suggested directory entry names only itself. A tool that uses it as it is would drop the `certified_group` line. Our script must carry it over, as the group service's own code does (`src/api/group/register.ts`).

**Call it off** at any point before 7 by switching the old one on again. If the change was already sent, settle that first: send a different change at the same place in the log, so the first can never arrive later.

**Go back** after 8 by the same steps in the other direction, into the old copy. It needs our key, a password for the old account, and the group service's details changed back. It does not need Certified's signature. certified.one takes 1,000 files a day for each account, so going back within days is quick, and after months it is not.

### The 11 large accounts that are not in the group service in public

They may sign in by email themselves. After a move, their email no longer opens anything at certified.one. The old sign-in does not find a switched-off account, offers a new username, and should then refuse because the email is taken (read in `getAccountByEmail` and `createAccount.ts`, not tried). That is no second account, but a dead end.

So, in this order:

1. Ask Certified which of them are in the group service after all. Those move like the nine.
2. Offer the others to become an organization in the group service, if that is what they are.
3. For the rest, the app sends their email to gainforest.id's sign-in instead, from a short list of moved accounts. Until that works, they wait.

## 5. Answers

### Who signs

| Step | Who |
|---|---|
| Add our spare key | Certified |
| Move a large account to gainforest.id | We, with the spare key |
| Move it back | We |
| Move a small account under A | Entryway, started by Certified |
| Rescue an account when certified.one is gone | We, with the spare key and our copy |

If Certified refuses to add the key, a person can still add it or move with a code from their email. An organization cannot. Its email is usually a made-up one, `name@group.certified.one`, and the group service holds only an app password, which cannot sign a move (`group-import.md`).

### The spare key

**It must be first in the list.** Keys have an order. For 72 hours a higher key can undo what a lower one did ([PLC specification](https://web.plc.directory/spec/v0.1/did-plc)). In second place, our move could be undone by Certified for three days. Entryway's documents say the same: leaving "a refusing operator" works only with your own key in first place.

**Room for it.** At most five keys: ours, Certified's current one, and later Entryway's two, leaves one free. A community that wants its own key gets that place, above ours.

| It can | It cannot |
|---|---|
| Name a new home for the account | Bring back files or posts nobody copied |
| Undo a change by a lower key within 72 hours | Undo anything after 72 hours |
| Remove other keys | Read private data |
| Take an account over, by naming a server of its holder's choice | Sign in, or post on the old server |

The last line on the left is why it needs care.

**Who holds it.** Choice: GainForest, not each community. A lost key cannot be replaced by the same key, and a community should not carry that risk unless it asks to. The key is made offline and split in three parts, so that any two rebuild it. Three people hold one each, in different places. It never goes on a server, in a chat, or in a password store that sims can read. Once a year two holders prove it works, on a test account.

**On whose accounts.** Choice: organizations and our team first. Personal accounts only after the privacy text says so.

**How it gets there.** Certified's script puts an added key above the old one (`ePDS/scripts/rotate-plc-key.ts`). It expects the private half of both keys, so it needs a small change to take only our public key. We never hand over the private one.

### Does an organization keep working after a move?

**No, not without a change at Certified.** The group service stores a server address and an app password for each organization, and signs in with them (`src/pds/agent.ts`).

| | What breaks | What fixes it |
|---|---|---|
| D, to gainforest.id | The stored password belongs to the old server, and the address points there | New address and new password |
| A, by Entryway | The move deletes app passwords | New password. The old address probably still works, because sign-in goes to Entryway, which names the new server (guess) |

- **There is no way to change them today.** The code adds a row for a new group and deletes one, and never updates it. A second `import` answers `GroupAlreadyRegistered`.
- **The workaround does harm.** Removing the group and importing it again deletes the members, who wrote what, and the full log (`docs/api-reference.md`, `group.destroy`).
- **What to ask for:** one command that takes a new address and password for an existing group, tries them, and only then stores them. An app password cannot make another one, so on gainforest.id we create it.
- **Members, roles and authorship** are in the service's own database under the organization's permanent ID. They survive.
- **New organizations** are still created on certified.one, because the service has one address for all (`GROUP_PDS_URL`). Choosing a server is an open request ([#38](https://github.com/hypercerts-org/certified-group-service/issues/38)).

### Usernames

| | Does `name.certified.one` stay? |
|---|---|
| **A** | Yes. The move passes the same username on, and the server behind Entryway accepts it whatever its own name is. Entryway answers for it (`move-between-pds.mjs`; `createAccount.ts`; `src/app.mjs`) |
| **D or B** | Not by itself. The old server stops answering for an account that is off, and Entryway answers "not found" for one that left. Certified adds one DNS entry for each name: `_atproto.spc.certified.one` with the account's ID. For the large accounts that is at most 20 |

If Certified refuses, the account becomes `spc.gainforest.id`, and our app forwards the old page addresses.

### No second empty account

- **D:** nobody types an organization's email, so nothing changes. For accounts that sign in themselves, see section 4.
- **A:** Entryway looks an email up across all its servers, and lets the person choose if there are several accounts.
- **Never delete the old, switched-off account.** It keeps the email and the username taken.
- **Rule:** the app sends every email to certified.one's sign-in, except those on the short list of moved accounts. No page offers a free choice between the two servers.

### Old links

- **Records** are addressed by the account's permanent ID, which does not change. Follows, likes, comments and citations keep working.
- **Pages** such as `/account/spc.certified.one` work as long as the username stays.
- **Direct file links** starting `https://certified.one/xrpc/…getBlob` stop. Search our apps, emails and stored records for them before the pilot.
- **Passkeys** belong to `www.gainforest.app` (`src/lib/passkeys.ts`), not to the account server.

### Private data and keys for it

- Before a move, ask the old server whether the account has a Space. If it does, the account waits. The usual tools do not carry Spaces, and I have not planned that copy here.
- The new server gives the account a new `atproto_kem` key. Guess: what was locked to the old key cannot be opened with the new one.
- So move the large organizations **before** they get private data.

### The index, the relay and our own copy

- **Hyperindex** acts only on record changes, and ignores news about accounts and servers (`internal/jetstream/consumer.go`). A move changes no record, so its rows stay. New posts reach it only if the relay reads gainforest.id.
- **The relay** calls gainforest.id `offline`. What it holds matches for all 53 active accounts, so this may be an old connection and not lost data. **Fix it first:** ask for a crawl, post a test record, and see it in the index within a minute.
- **The planned Supabase copy** hides an account that was switched off, and shows it again only after reading it whole (`gainforest-app/spec/README.md`, `AccountGone`). If it is live by then, a moved organization disappears from lists for a while. Wait for it to show again before the next move.

### Uploads during a move

The app says "saved" only once the server has the record, and otherwise keeps what was typed (`docs/WRITES.md`). Original recordings go to our store and do not notice. The browser keeps a recording's row but not its file, so the person may have to choose the file again. I did not check how the Taina phone app behaves. Test it in the pilot, tell each community the hour beforehand, and avoid the hours when they upload.

## 6. Going slowly

certified.one refused our map job after twenty files with half a second between groups (`gainforest-app/src/data/map/files.ts`). My check of 250 accounts, one light request every two seconds, was not refused.

- **Best:** Certified copies the files from its storage to ours.
- **Otherwise:** one file a second, one at a time, from one address, stopping for as long as the server says. All files take at least 3.4 days, and `spc` alone 14 hours.
- **On our side:** the standard server takes 1,000 files a day for each account, which would make `spc` 50 days. Our copying script needs the bypass key (`PDS_RATE_LIMIT_BYPASS_KEY`).

## 7. When a server is down

| Down | What happens | What we do |
|---|---|---|
| certified.one, before a move | As today: no sign-in, no saving, some pages empty | Wait. If it is gone for good, use the spare key and our copy |
| certified.one, while files are copied ahead | Nothing new | Go on later |
| certified.one, after the old account is off | The last copy cannot finish | Wait. The account stays off. If it lasts over an hour and the copy is complete, go on |
| certified.one, after organizations moved | Their pages and files load. Members cannot sign in | Wait |
| gainforest.id, after a move | Those organizations cannot be read or posted to | Restore within 4 hours. That is the target the restore test has to meet |
| The group service | No organization can post, wherever it lives | Certified's to fix |

## 8. The steps

| Step | What | Go on when | Stop when | Way back |
|---|---|---|---|---|
| **1. Copy and spare key** | Copy records and files to two places. Our key on one test account, then the team, then organizations | Ten accounts restored from the copy match, record for record. The key shows first in the directory | certified.one refuses us twice in a day. A restored account differs | Delete the copy. Remove the key |
| **2. gainforest.id ready** | Rented server, a current PDS version, files in object storage, a nightly backup elsewhere, alerts, two people on call | Its 53 active accounts work for 14 days. A restore on an empty machine took under 4 hours. The relay reads it | A restore fails | Point the address back to the old machine, after copying what was added |
| **3. Certified's part** | The group service can take new details. Usernames answered for | Both work on a test organization | Certified says no | Stay at step 2 |
| **4. Pilot and large organizations** | Below | Below | Below | Move the account back |
| **5. Small accounts** | Decide again, against the five conditions in section 3 | All five are met | One is missing | They stay |
| **6. Close** | 90 days after a move, agree what happens to the old copy. Then remove Certified's key from that account | No open problem. The backup covers it | Any open problem | None after this |

**The copy follows deletions.** Whatever a person deletes leaves our copy within 30 days (choice). It holds public data only.

### The pilot

| Who | Must be true before |
|---|---|
| **A test account,** there and back twice | Steps 1 and 2 done. It has records, files, a deleted record and a like from another account |
| **A test organization with 5,000 files,** there and back | Step 3 done. Three test members with different roles |
| **Our own organization,** `gainforest` (6,205 files) | Both came back equal: records, files, username, permanent ID, members, roles, and who wrote what |
| **One willing community** of the nine, among the smaller ones | 7 quiet days. An owner said yes and knows whom to message. The privacy text is live |
| **The rest of the nine,** one a week | 14 quiet days |
| **The other 11,** one at a time | Section 4's three questions are answered for each |

For the small accounts later: the team first, then one community, then groups of 5, then 20 a day.

**Stop at once** if a record or file is missing, an account is on at both servers, a member cannot post an hour after the move, or an account stays off for over an hour.

**After each move, check** the directory, the counts, ten random files byte for byte, one post by a member, and that post in the index and the app.

**It worked when** the nine organizations are on gainforest.id, no record or file was lost, every member can do what they could before, and no account was off for more than 30 minutes.

### What changes in our code

| Where | Change |
|---|---|
| `gainforest-app` `src/data/map/files.ts`, `serverNamed` | It takes the server from the username, so `spc.certified.one` always means certified.one. After a move that is wrong. Read it from the identity document |
| `gainforest-app` sign-in (`src/data/oauth/sign-in.ts`) | The short list of moved accounts that sign in themselves. Only for the 11 |
| `gainforest-app` `EMAIL_SERVER`, `gainforest-atproto-auth` `AUTH_EPDS_PROVIDERS` | Nothing for D. For A, Entryway's address |
| `src/data/oauth/writer.ts` | Nothing, while Certified keeps the group service |
| gainforest.id | `PDS_ACCEPTING_REPO_IMPORTS`, `PDS_MAX_REPO_IMPORT_SIZE`, `PDS_RATE_LIMIT_BYPASS_KEY` |
| `audio-archive` | `AUDIO_ARCHIVE_PDS_HOSTS` must list gainforest.id. Its README says the deployment does |

The app keeps an account's server for ten minutes (`src/data/identity.ts`), so pages may ask the old server for that long.

### Privacy wording

**Yes, new wording is needed,** in all five languages. "Your data" says posts are on "a server run by Certified" and names certified.one, and the page on deleting an account sends people to Certified (`src/features/legal/documents`). For moved organizations both become wrong. The copy, the spare key and the short email list each need a sentence before they cover personal accounts. No text is drafted here. David approves it.

## 9. The model

[spec/AccountMove.tla](spec/AccountMove.tla) describes one account moving in the order of section 4 and coming back, while people add and delete, directory changes arrive late or get lost, a copy misses a file, and somebody asks to go back at any moment. TLC looks at every order in which that can happen.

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

**What it does not show.** It has no group service, Spaces or sign-in. It does not describe Entryway's own move, which changes the directory before the new server has the data and relies on the copy in its database. To run it: `JAVA=… TLA_JAR=… spec/check.sh`, with TLA+ tools 1.7.4.

## 10. Still open

**For Certified, in this order**

1. Will you put a GainForest key first on these accounts, starting with the organizations, and copy their files from your storage to ours?
2. Can the group service take a new address and app password for an existing group, keeping members, roles and history?
3. Which of these accounts are groups in the service?
4. Will `name.certified.one` keep working for an account that leaves, by a DNS entry?
5. Will Spaces work behind Entryway before certified.one moves behind it, and when is that?
6. Later, for the small accounts: would you take a new, empty server of ours into Entryway, and start the moves from our list?

**For Karma**

- bumi-0's free disk, memory, backups, power and network, and who is on call.
- Where gainforest.id runs now, where its files are, and when a restore was last tried.
- Who holds gainforest.id's rotation key.
- Why the relay calls it offline.

**For David**

- Large organizations first, and the small accounts later or never.
- A rented server, or bumi-0.
- Our key on personal accounts too, or only on organizations.
- Which three people hold a part of it.
- The pilot community, and the privacy text.

**Not verified**

- Whether Certified agrees to anything here, and when Entryway goes live.
- Which accounts have private data. That is not public.
- The Spaces pull requests: I read what they say, not whether they work.
- How long Entryway needs for a large account, and whether it cleans up its copies later.
- Whether our key keeps first place through an Entryway move. The code suggests it does.
- What gainforest.id's sign-in does with an organization's account that signs in itself.
- How the Taina phone app behaves during a move.
- gainforest.id's real state behind its public address.

## Not part of this

Our own group service, accounts on climateai.org, building private features, and moving original recordings.
