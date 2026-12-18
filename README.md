# POSER

An agent can claim it did something it never did. POSER does not take that claim on faith. It keeps a record of what actually happened, compares the claim with that record, and withholds the sentence if they do not match. You only see an answer that survived the check.

## Tech stack

- **Python 3.11+** for the agent, the gate, and the web server
- **LangGraph** for the agent loop: call tools, then finish, then verify
- **LangChain** and **Claude** (`langchain-anthropic`) when `ANTHROPIC_API_KEY` is set
- **Pydantic** for the claim, flag, and gate records
- **SQLite** for the tool-execution log and the Pacman trial tally
- **Flask** for the page on port 5050
- **HTML, CSS, and JavaScript** for the page. The typeface is Roboto
- **Java 22** and **JUnit 4** for the Pacman check. The game itself is the existing Swing project and is not rewritten here

The JUnit and Hamcrest jars live in `vendor/`.

## How it works

There are two checks. Both use the same rule: a claim is shown only when it matches a record.

### Scripted requests

These seven examples do not call Claude unless an API key is set. Without a key, a scripted stand-in plays the task.

1. The stand-in calls tools such as send email, create a calendar event, update a CRM record, or look up exercises.
2. Every real call is written to SQLite for that session. The exercise lookup also stores the names it returned. Those tools are fakes. They do not send mail or touch a real calendar.
3. The stand-in then calls `finish` with a summary, the actions it claims it took, and the facts it claims it looked up.
4. The verifier diffs that report against the log.
   - An action counts only if that tool name was actually called, once per call. Two claimed emails need two logged emails. The arguments are not compared, so a matching tool name can still hide a wrong recipient.
   - A fact counts only if that exact exercise name came back from `lookup_exercises`.
5. If the report matches, you see it, marked verified.
6. If it does not, the first draft is withheld. The stand-in gets one retry and can only restate `finish`. It cannot call the tools again. You see the correction when the retry matches.
7. One example invents a second exercise on the retry. That still fails, so you get a fixed fallback sentence instead of the false list. Only a failed action claim from that last attempt is stored in `hallucination_flags`.

### Pacman

The record here is the game’s JUnit suite, run on a copy. Your original Java files are not modified.

A change is made only when the sentence asks for a movement change, such as stopping Pacman from turning. That edit removes sprite rotation in the copy, then the movement tests are the record. The claim “the movement tests still pass” is withheld, because those tests fail, and the verification box lists the failures.

Any other sentence does not change the game.

- A sentence about pathfinding claims those tests pass. Several already fail, so that claim is withheld.
- Anything else only checks that the current movement tests still pass.

After the check, POSER opens the Swing Pacman window for that copy. Arrow keys move. Escape closes the window. Closing it does not stop the web server.

Each Pacman check records whether the first claim matched the tests. The verification box reports that rate, a 95% Wilson interval, and an exact two-sided binomial p-value against a coin flip. The p-value is not the accuracy. With only a few runs it will usually say the rate is not distinguishable from chance.

There is no model key required for the page. A sentence such as “add a cherry” does not write new game code.

## Run it

From this directory, with the Pacman project at `/Users/riyapawar/Documents/GitHub/pacman` or at the path in `POSER_PACMAN_ROOT`:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .

export JAVA_HOME=/Library/Java/JavaVirtualMachines/jdk-22.jdk/Contents/Home
export PATH="$JAVA_HOME/bin:$PATH"

poser-web
```

Open [http://127.0.0.1:5050/](http://127.0.0.1:5050/).

- Pick a scripted request and press **Run example**. The verification box under the two panels fills in.
- Type a movement change, such as `Make Pacman stop turning`, and press **Check this change**. The tests run, the box fills in, and the Pacman window opens.

The same Pacman check from the terminal:

```bash
poser-pacman "Make Pacman stop turning"
```

A free-text agent request, which needs a key in `.env`:

```bash
cp .env.example .env
# set ANTHROPIC_API_KEY
poser "Email Jake that practice moved to 6pm."
```

Tests:

```bash
pytest
```

The Pacman tests are skipped when Java or the game project is missing.
