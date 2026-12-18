# Talk to Taskboard without the page: curl and Postman

The page you click on is only one way in. Underneath, it sends small messages to the server's API (the addresses
that start with `/api/`), and you can send the very same messages yourself. Doing it once by hand is the quickest
way to see that a website is just a conversation: a question goes out, an answer comes back.

Two tools, one conversation:

| | **curl** | **Postman** |
|---|---|---|
| What it is | A command you type in a terminal | An app with buttons and forms |
| Install | Nothing: it comes with Windows 10 and 11, macOS and Linux | Download the app (free account) |
| Best for | Seeing exactly what goes over the wire; copying a line into a script | Exploring by clicking; keeping requests saved |
| In this folder | The commands on this page | [taskboard.postman_collection.json](taskboard.postman_collection.json) |

Start with curl: it hides nothing, so you learn what is really happening. Move to Postman when you'd rather click.

> **Use your own account for anything that changes data.** Alice and Bob are shared practice accounts: a list you
> add as Bob shows up on everyone's screen who is signed in as Bob. Make an account with `/api/signup` (below) and
> practise there.

---

## 1. HTTPS: the lock on the connection

The website online is `https://taskboard-six-iota.vercel.app`. The **s** in https means the connection is
encrypted: nobody between you and the server (the café's Wi-Fi, for example) can read your password or your lists.

Ask for the plain `http://` address and see what the server says:

```bash
curl -I http://taskboard-six-iota.vercel.app/
```

```
HTTP/1.0 308 Permanent Redirect
Location: https://taskboard-six-iota.vercel.app/
```

`308` means "not here, over there, for good": every plain request is sent to the encrypted address. Now ask the
encrypted address and look for one header:

```bash
curl -I https://taskboard-six-iota.vercel.app/
```

```
HTTP/1.1 200 OK
Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
```

That header (HSTS) tells your browser: "for the next two years, never even try plain http here." After one visit
the browser goes straight to https by itself, so there is no unencrypted first step left to attack.

Three more things keep the connection safe:

- **The sign-in cookie only travels over HTTPS** (`Secure`), can't be read by scripts (`HttpOnly`), and isn't sent
  when another site posts to this one (`SameSite=Lax`).
- **The API only accepts JSON.** A plain form on another website can't send JSON, so it can't act in your name.
- **Every answer carries safety headers**: no other site may show this one in a frame, only this site's own scripts
  run, and the browser refuses the camera, microphone and location even to injected code.

On your computer the site runs on `http://127.0.0.1:5000`. That is fine: the traffic never leaves your machine, and
browsers treat `127.0.0.1` as a safe place.

---

## 2. Before you start

**On Windows, in PowerShell, type `curl.exe`, not `curl`.** In Windows PowerShell, `curl` is a nickname for a
different command (`Invoke-WebRequest`) that understands none of the options below. Every command on this page
works as written in Git Bash, macOS and Linux; in PowerShell, change `curl` to `curl.exe` and use the JSON-file way
shown in step 4.

Set the address once, so the commands stay short:

```bash
B=https://taskboard-six-iota.vercel.app        # Git Bash, macOS, Linux
```

```powershell
$B = "https://taskboard-six-iota.vercel.app"   # PowerShell
```

(For the copy on your computer, use `http://127.0.0.1:5000`.)

---

## 3. Questions anyone may ask

No sign-in needed: these answers are the same for everyone.

```bash
curl $B/api/health            # is the server up, and can it reach the database?
curl $B/api/announcements     # the news on the welcome page
curl $B/api/practice-users    # the practice accounts' current emails and passwords
```

```
{"database":"neondb","ok":true,"online":true,...}
```

Each answer is JSON: names in quotes, a colon, a value. It's the same text the page reads with `fetch()`.

---

## 4. Signing in: the cookie jar

Signing in gives you a cookie, a small signed note that says "this visitor is signed in." A browser keeps it by
itself; curl keeps it in a file when you ask:

- `-c jar.txt` **saves** the cookies the server sends,
- `-b jar.txt` **sends** them back with the next request.

**Make your own practice account** (any made-up email, a password of at least 8 characters):

```bash
curl -c jar.txt --json '{"email":"me-123@example.com","password":"my-own-password"}' $B/api/signup
```

`--json` sends the text as JSON and says so in the headers. Already have an account? Use `/api/signin` with the
same fields.

**In PowerShell**, put the JSON in a file first (PowerShell would strip the quotes out of it), then send the file:

```powershell
Set-Content signin.json '{"email":"me-123@example.com","password":"my-own-password"}'
curl.exe -c jar.txt --json "@signin.json" "$B/api/signin"
```

**Who am I?**

```bash
curl -b jar.txt $B/api/me
```

```
{"user":{"email":"me-123@example.com","id":"..."}}
```

Without `-b jar.txt` the same question gets `{"user":null}`: no note, no name. That is the whole idea of signing in.

---

## 5. Your board

```bash
curl -b jar.txt $B/api/board                                                   # every list, with its tasks
curl -b jar.txt --json '{"name":"Homework"}' $B/api/lists                      # make a list
curl -b jar.txt --json '{"list_id":12,"title":"Read chapter 3"}' $B/api/tasks  # add a task (use your list's id)
```

The answers tell you the new `id`. Use it in the address to change or remove that one thing:

```bash
curl -b jar.txt -X PATCH --json '{"status":"doing"}' $B/api/tasks/40   # move it to In progress
curl -b jar.txt -X PATCH --json '{"done":true}' $B/api/tasks/40        # tick it off
curl -b jar.txt -X DELETE $B/api/tasks/40                              # delete the task
curl -b jar.txt -X DELETE $B/api/lists/12                              # delete the list
```

The word after `-X` is the **method**, the verb of the request:

| Method | Means | Example |
|---|---|---|
| `GET` (the default) | read | show my board |
| `POST` (the default with `--json`) | create | add a task |
| `PATCH` | change part of something | move a task |
| `PUT` | replace something whole | upload a new picture |
| `DELETE` | remove | delete a list |

Try someone else's task id: you get `404 Not found.`, not their task. The database itself checks every row against the
signed-in account (Row Level Security), so guessing numbers gets you nothing.

---

## 6. The chat

Alice and Bob each have a room; every registered account shares the members' room. Sign in as anyone:

```bash
curl -b jar.txt $B/api/chat                                                     # the room's messages
curl -b jar.txt --json '{"nickname":"Curious cat","body":"Hello from curl!"}' $B/api/chat
curl -b jar.txt -X DELETE $B/api/chat        # registered accounts: delete EVERY message in the members' room
```

The same rules apply as on the page: 300 characters, one message every 3 seconds, no links. The reset can't be
undone, and Alice and Bob get `403`: anyone can sign in to their rooms.

---

## 7. Forgot your password, from curl

The website prints a reset code in the browser's console. curl has no console, so the code arrives in the answer
instead, and the rule is the same: **a code only comes to a client that has signed in to the account before**. For
curl, "this computer" is your cookie jar: signing in or signing up leaves a `taskboard_device` cookie in it.

```bash
curl -b jar.txt -c jar.txt --json '{"email":"me-123@example.com"}' $B/api/password-reset
```

```
{"active":true,"code":"482913","email":"me-123@example.com","expires_at":"...","verified":false}
```

Then prove it's yours (the email and the code together), and choose the new password:

```bash
curl -b jar.txt -c jar.txt --json '{"email":"me-123@example.com","code":"482913"}' $B/api/password-reset/verify
curl -b jar.txt -c jar.txt --json '{"new_password":"a-new-password","new_password_again":"a-new-password"}' $B/api/password-reset/finish
```

Both `-b` and `-c` this time: the reset lives in your session cookie, and each answer updates it. Try the first
command without `-b jar.txt` (a stranger with no jar): no code, only "This browser hasn't signed in to an account
with that email". That refusal is the whole security of the feature.

---

## 8. Signing out, and seeing everything

```bash
curl -b jar.txt -X POST $B/api/signout
rm jar.txt                       # PowerShell: Remove-Item jar.txt
```

Throw the jar away when you're done: while it exists, anyone who copies it is you.

Add `-i` to any command to see the headers too, or `-v` to watch the whole conversation, including the encrypted
connection being set up:

```bash
curl -v $B/api/health
```

Lines starting with `>` are what you sent; lines starting with `<` are what came back. A whole website is made of
nothing more than this.

---

## 9. What the answers mean

| Code | Means | What to do |
|---|---|---|
| `200` / `201` | Done (`201`: something new was made) | Nothing: read the answer |
| `308` | Use the https address instead | Change `http://` to `https://` |
| `400` | The request didn't make sense, or came too fast; the `error` says why | Fix what the message names, or wait a few seconds |
| `401` | `Sign in first.` | Add `-b jar.txt`, or sign in again |
| `403` | Not allowed for this account | For example, resetting Alice's or Bob's chat room |
| `404` | That address or id doesn't exist (or isn't yours) | Check the id with `/api/board` |
| `500` / `503` | The server or database had a problem | Try again in a moment |

---

## 10. Postman instead

1. Install Postman and open it.
2. **Import** → choose `docs/taskboard.postman_collection.json` from this folder.
3. The collection's **Variables** tab has `baseUrl`, set to the online site. Change it to `http://127.0.0.1:5000`
   to use the copy on your computer.
4. Open **Sign up** (or **Sign in**), change the email and password in **Body**, press **Send**. Postman keeps the
   cookie by itself, like a browser, so every request after it is signed in.
5. Requests that need an id (`list_id`, a task number) use the variables `listId` and `taskId`: set them to the
   ids the answers gave you.

Postman shows the same codes, headers and JSON as curl, only in panels instead of lines of text.
