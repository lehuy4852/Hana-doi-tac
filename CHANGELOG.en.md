# Changelog

*[Tiếng Việt](CHANGELOG.md) · **English***

Hana version history, newest first. Read it in the app under **Settings → Updates**.

Format: each version is a `## [x.y.z] - date` block, with changes grouped under `### Added / Fixed / Improved / Security`.

## [1.3.0] - 2026-12-31
### Security
- **The install package no longer carries readable code.** The server part is compiled and the interface scripts are minified, so opening the package shows no readable code. Hana works as before.
- **Updates come from a separate install repository.** The install file, version number and changelog live in the public repository `lehuy4852/Hana-cai-dat`. New install link: `https://raw.githubusercontent.com/lehuy4852/Hana-cai-dat/main/hana-hostinger.yml`. Machines already installed need nothing: Update works as before.

## [1.2.0] - 2026-12-31
### Added
- **One account per staff member.** Open Advanced → Staff permissions and add a self-run staff member. They sign in at `/staff`, connect their own Zalo, create and train assistants and turn the bots on. You see each person's assistants, Zalo accounts and change history, and can remove a permission, stop the bots or lock the account at any time. Staff cannot see other brains, Pages or settings.
- **The Zalo assistant reads group polls.** Ask who chose which option and who has not voted.
- **Cost by assistant.** The Usage page shows how much each assistant uses.

## [1.1.1] - 2026-12-31
### Fixed
- **Guide buttons open.** Guide links in Hana used to lead to a page that does not exist. Guides now open inside Hana and always match the running version.
- **Advanced commands work.** The roll-back command and the command that fetches the install file point at the Hana package. The terminal command is now `hana`; the old one keeps working.
- **The guides use the name Hana.** The install pages are rewritten, shorter, for how Hana is installed.

## [1.1.0] - 2026-12-25
### Added
- **Posts page: posts to your Pages from Google Drive links.** Paste one Drive folder link per Page. Each sub-folder is a post, its name is when it goes out (for example `26-12 19h00`), and it holds photos or one video plus a caption file. Hana reads the folder every 15 minutes, shows a calendar by Page and posts on time. A post with no time, caption or media is not posted and shows what to fix.
- **A Zalo group is told when a Page needs a person.** When a customer complains or asks what the assistant cannot answer, Hana sends a holding line, stops the assistant in that chat and posts to the Zalo group you pick. Turn it on in the Posts page, Zalo assistant card.
- **The Zalo assistant manages groups.** List, add and remove members, create and delete reminders, tag everyone or chosen people.
### Fixed
- **A fresh install no longer shows a raw code in the red notice.** Before an AI brain is connected it reads "No AI model connected, click to connect".
- **Scheduled jobs always run on the brain that made them.** A schedule could run on another brain that happened to be open, so the assistant lost its Zalo tools and documents.
- **Hana is named Hana everywhere on screen.** The line showing what an assistant is doing, the settings shown when installing on Hostinger, the forgotten-password help and the error messages no longer carry the old name.
- **Forgotten password on a server: the help names the right variables.** The Environment box uses `HANA_ADMIN_USER` and `HANA_ADMIN_PASSWORD`. Old names already in use keep working.

## [1.0.0] - 2026-12-01
### Added
- **A home page of ready-made tasks.** Hana opens on a box to type what you need and cards for common jobs: orders report, write a post, check ad results, watch a competitor page, summarize a video, reply to customers.
- **A sidebar of five items.** Home, Chat, AI team, Tasks, Connections. Everything else sits under Advanced.
