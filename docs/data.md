# The day file

The folder `Spigolature/data` of the vault has one JSON file for each day, such as `data/2026/2026-03-10.json`. This page describes version 2, for somebody who wants to read the data with another tool.

Only read these files. A scan writes them again when a source has something new.

- A time is a text in the ISO 8601 format, with its offset from UTC. The offset can be different from the time zone of the config.
- A text that is not known is empty, and a time that is not known is `null`.
- A file from an older version can have fewer keys. If `version` is more than 2, the keys can have another meaning.

## The day

| Key | Type | Meaning |
|---|---|---|
| `version` | number | the version of the format |
| `date` | text | the day, in the time zone of the config |
| `done` | list of texts | the sources that answered after the end of the day, so nothing is missing. A name can have a number after it, such as `github:2`: the version of what the source reads |
| `failed` | list of texts | the sources that did not answer to the last scan |
| `commits` | list | see below |
| `requests` | list | see below |
| `cards` | list | see below |
| `sessions` | list | see below |
| `usage` | list | see below |
| `documents` | list | see below |

## `commits`

The commits of the user, in every branch.

| Key | Type | Meaning |
|---|---|---|
| `repo` | text | the repository: `owner/name` from its remote, or its folder |
| `time` | time or `null` | the author time |
| `sha` | text | the full identifier |
| `subject` | text | the first line of the message |

## `requests`

The pull requests of GitHub and the merge requests of GitLab.

| Key | Type | Meaning |
|---|---|---|
| `repo` | text | `owner/name` |
| `number` | number | the number in the repository |
| `title` | text | the title at the last scan of the day |
| `url` | text | the address of the page |
| `opened` | time or `null` | when somebody opened it |
| `merged` | time or `null` | when somebody merged it |
| `did` | list of texts | what the user did on this day: `opened`, `merged`, `reviewed` |
| `ready` | time or `null` | when it was ready for a review. Only a pull request of GitHub, of the user and with a review of another person, has it. A review after the merge does not count |
| `first_review` | time or `null` | the first review of another person, with the same rule |

## `cards`

The cards of Jira and the issues of Linear that the user moved, or that a text of the day names.

| Key | Type | Meaning |
|---|---|---|
| `key` | text | the key, such as `SHOP-12` |
| `title` | text | the title |
| `status` | text | the status at the last scan of the day |
| `url` | text | the address of the page |

## `sessions`

The sessions with a coding agent. There is no text of the conversation.

| Key | Type | Meaning |
|---|---|---|
| `tool` | text | `claude` or `omp` |
| `id` | text | the identifier that the tool gives |
| `project` | text | the project of its folder |
| `title` | text | the title that the tool or the user gave |

## `usage`

The answers of the models. There is one row for each tool, account, model, role and project.

| Key | Type | Meaning |
|---|---|---|
| `tool` | text | `claude` or `omp` |
| `account` | text | the first characters of the account, or the name of the provider |
| `model` | text | the name of the model |
| `role` | text | who did the work: `main`, `subagent`, `advisor`, `service`, or `estimate` for a cost that is not from a session |
| `area` | text | the first folder below a root of `[git]` |
| `project` | text | the second folder below a root of `[git]` |
| `messages` | number | the number of answers |
| `input` | number | the tokens of the questions that are not in the cache |
| `output` | number | the tokens of the answers |
| `cache_read` | number | the tokens that the cache gives again |
| `cache_write` | number | the tokens that go in the cache |
| `cost` | number | the list price in dollars, not the bill |

## `documents`

The notes of the vault with a type and a status, on the day of their name.

| Key | Type | Meaning |
|---|---|---|
| `path` | text | the path in the vault, with no `.md` |
| `type` | text | such as `plan` or `spec` |
| `status` | text | the status at the last scan |

## Example

```json
{
 "version": 2,
 "date": "2026-03-10",
 "done": ["git", "github:2"],
 "failed": ["jira"],
 "commits": [
  {
   "repo": "shop/storefront",
   "time": "2026-03-10T09:15:00+01:00",
   "sha": "0123456789abcdef0123456789abcdef01234567",
   "subject": "fix: keep the cart after the login"
  }
 ],
 "requests": [
  {
   "repo": "shop/storefront",
   "number": 41,
   "title": "SHOP-12: keep the cart after the login",
   "url": "https://github.com/shop/storefront/pull/41",
   "opened": "2026-03-09T08:00:00+00:00",
   "merged": "2026-03-10T14:30:00+00:00",
   "did": ["merged"],
   "ready": "2026-03-09T08:00:00+00:00",
   "first_review": "2026-03-10T10:00:00+00:00"
  }
 ],
 "cards": [
  {
   "key": "SHOP-12",
   "title": "The cart is empty after the login",
   "status": "Done",
   "url": "https://shop.example/browse/SHOP-12"
  }
 ],
 "sessions": [
  {"tool": "omp", "id": "s1", "project": "storefront", "title": "Keep the cart after the login"}
 ],
 "usage": [
  {
   "tool": "omp",
   "account": "a1b2c3d4",
   "model": "claude-opus-5",
   "role": "main",
   "area": "shop",
   "project": "storefront",
   "messages": 12,
   "input": 900,
   "output": 4200,
   "cache_read": 310000,
   "cache_write": 28000,
   "cost": 0.4395
  }
 ],
 "documents": [
  {"path": "plans/2026-03-10-cart", "type": "plan", "status": "in-progress"}
 ]
}
```
