# What we did, explained simply

*December 2026. A plain-language story of the NILM project so far.*

---

## 1. What is this project?

Imagine your house has one big pipe that brings in electricity, like a water pipe
brings in water. Every machine in the house (kettle, fan, toaster) drinks from that pipe.

We clip a little **ear** around a wire. It listens to how much electricity is flowing.
We never cut or touch the wire itself; the ear just clips on the outside.

Each machine "sounds" different when it turns on:

- A **kettle** goes *whoosh*, a big steady gulp.
- A **fan** goes *hmm*, a small wobbly sip.
- A **blender** goes *VRRR*, loud and spiky at the start.

A tiny cheap computer (an **ESP32-C3**, about the price of a chocolate bar) listens to the
ear and guesses: *"Somebody just turned on the kettle!"*

That's it. One ear, one tiny brain, and it tells you which machines are running.

---

## 2. Where were we before?

The little brain already worked. It could hear switch-ons and guess the machine.
We taught it using **recordings from other people's labs** (two big public collections
called WHITED and TDHA), and a few of our own recordings at home.

But "it works on my desk" is not the same as **science**. Science asks:

- *How do you know it works?*
- *Would it work in somebody else's house?*
- *What happens when it hears a machine it has never met?*
- *Can someone else repeat your test and get the same answer?*

Our job was to answer those questions honestly.

---

## 3. What we did, step by step

### Step 1: We tidied the toy box

A helper had left lots of work lying around, not saved. We checked that every piece
worked (all the tests passed), then saved it neatly in labelled boxes (git commits).

### Step 2: We ran fair tests

Think of a spelling test. If the teacher gives you the **same words you practised**, you'll
look like a genius, but that's cheating. A fair test uses **words you've never seen**.

So when we tested the brain, we always hid **whole machines** from it during learning,
then tested on those hidden machines. Not just hidden recordings: hidden *machines*.

We did five experiments:

**Experiment 1: Does practising with "messy" sounds help?**
During learning we made the recordings sound like our cheap ear would hear them:
a bit fuzzy, a bit too loud or too quiet, with other machines humming in the background.

*Answer:* it seemed to help a little (69% right → 75% right on our own board).
**But** we only had 26 recordings from home, so the result is too wobbly to trust.
It's like flipping a coin 6 times: you can't tell if the coin is fair yet.

**Experiment 2: Can it say "I don't know this one"?**
This is important. If a hair-straightener turns on and the brain has never met one,
it should say **"I don't know"**, not confidently shout "KETTLE!"

We tried six ways of saying "I don't know". One way (measuring how *far* a new sound is from
every sound the brain has learned) looked **much** better: a score of 0.90 versus 0.73.

Then we looked closer, and found a trick hiding in the numbers.
One unknown machine, a **humidifier**, had 149 recordings, almost half of all of them.
The new method was good at that one machine, and because it had so many recordings,
it made the whole score look great.

When we counted **each machine once**, like giving each kid in class one vote, the two
methods tied: 0.814 vs 0.813.

> **This is our most important discovery.** If you count recordings instead of machines, you
> can fool yourself into thinking a method is better than it is. Other researchers can
> make the same mistake, so this is worth telling the world.

**Experiment 3: How many examples does a family need to show it?**
We pretended a family labels a few switch-ons of their own machines: "this one is my blender".

- 0 examples → 77% right (it **never** recognised the blender: it thought it was a power drill!)
- **1 example each** → 91% right
- 3 examples each → 96% right

So just **one** "this is my blender" helps a lot. This was the biggest improvement we found.
(Careful: the examples and the tests came from the same day, so in real life it may be a bit lower.)

**Experiment 4: Which clues does the brain use?**
The brain looks at 32 clues about each sound. We took clues away to see which ones mattered.
The **"how it starts"** clues (the first few moments after switching on) matter most.
Take them away and the brain gets much worse.

**Experiment 5: Does it work on a different day?**
We taught it on one day and tested on another day: 77% right.
We wanted to test on a **different house** too, but we only have recordings from one house so far.

### Step 3: We measured the tiny brain itself

From the board's own diary (its log files) we found:

- It takes about **0.16 seconds** to recognise a machine. Faster than a blink.
- The brain's knowledge takes up **245 KB**, which fits easily in the chip.
- It never fell behind while listening (no late samples in 113 recordings).

### Step 4: We wrote it up like real scientists

We wrote a **5-page research paper** (`paper/main.pdf`) in the format that engineering
conferences use. It has the experiments, charts, tables and 44 references to other
people's work. Every number in it can be recreated by running one command.

The paper is **honest**: it says clearly where we don't have enough evidence yet.

### Step 5: We built tools for collecting more data

The biggest problem is that we only have **26 recordings from one house**. To fix that, we
need lots more, and we need to know **for sure** which machine was really on each time.

So a team of 13 helper-robots (AI agents) built:

1. **A smart-plug tattletale** (`tools/plug_logger.py`).
   You plug each machine into a smart plug. The plug writes down exactly when its machine
   was on. Now we have a truthful witness that isn't the brain and isn't someone's memory.

2. **A matcher** (`tools/match_events.py`).
   It compares what the brain heard with what the plugs say, and writes:
   - the correct names for each recording (so you don't have to type them),
   - a report card: how many switch-ons the brain caught, missed, or imagined.

3. **A name tag on every diary** (firmware version 0.2).
   Every recording now says which brain version and settings made it,
   so nobody gets confused later. *(Not installed on the board yet.)*

4. **A one-button refresh** (`python -m experiments.refresh`).
   Add new recordings, press the button, and all the experiments, charts and numbers update.

5. **A how-to guide** (`docs/experiments/COLLECTION_GUIDE.md`).
   What to buy, how to stay safe, which 12 machines to record, a 10-session plan,
   and a checklist.

Then other helper-robots **checked** that work and tried to break it. They found 13 problems,
and every one was fixed. Finally we ran every test again ourselves. Everything passed.

---

## 4. What we learned, in one breath

> A cheap little chip *can* recognise machines from one clip-on ear, fast and with
> little memory. Fancy tricks didn't clearly help yet, and one of them only *looked* good
> because of how it was counted. What helped most was the family showing it **one
> example** of each machine.

---

## 5. What's left, and who does it

| What | Who | Why |
|---|---|---|
| Buy 5 energy-monitoring smart plugs (Tasmota) | **You** | They're the truthful witness |
| Record 12 machines, about 30 switch-ons each, over 10 sessions, in 2 houses | **You** | 26 recordings is too few to be sure of anything |
| Install firmware 0.2 on the board | **You** (optional) | So every new recording has its name tag |
| Run the matcher, check its suggested names, press refresh | **You**, then the computer does the rest | Updates all the results |
| Pick a licence and add the author names to the paper | **You** | Needed before sharing or submitting |
| Rewrite the paper with the new numbers | **Claude**, when the data is ready | About a day of work |

**Safety rule, always:** the ear only clips **around** a wire. Never open the fuse box,
never touch bare mains wires. If you ever want to measure voltage too, a qualified
electrician must check the wiring first.

---

## 6. Where to find things

| Thing | Place |
|---|---|
| The paper | `paper/main.pdf` (how to rebuild it: `paper/README.md`) |
| The experiments | `experiments/study.py`, results in `docs/experiments/results/` |
| The collection guide | `docs/experiments/COLLECTION_GUIDE.md` |
| Smart-plug tools | `tools/plug_logger.py`, `tools/match_events.py` |
| The big plan | `docs/ROADMAP.md` |
