# How it works

What happens when you ask Claude to run a simulation, and what the words on the other pages mean.

## The pieces

```text
 You ──ask──▶ Claude ──tool call──▶ viva-mcp ──▶ compose-api ──▶ computing cluster
                ▲                                     │
                └──────────── answers, as data ◀──────┘
```

**Claude** reads your request and decides which of the connector's tools to use, and in what order.

**viva-mcp** is the connector: a small service that turns Claude's tool calls into requests to
compose-api and passes the answers back. It stores none of your models or results.

**compose-api** is the simulation service run by UConn Health. It holds the catalog of models and
simulators, queues runs on a computing cluster, stores the results, and answers questions about them.
It also has its own website ([compose.cam.uchc.edu/ui](https://compose.cam.uchc.edu/ui/)) and a
command-line tool; viva-mcp is the way in from Claude.

**MCP** (Model Context Protocol) is the open standard Claude uses to talk to connectors. It's why the
same connector also works in other MCP-capable tools, such as Claude Code ([Other ways to use
it](other-ways.md)).

## Models

A **model** here is a published, machine-readable description of a biological system, usually in
**SBML** (Systems Biology Markup Language), the standard format most simulators read. A model usually
comes with a **SED-ML** file (Simulation Experiment Description Markup Language). That file says exactly
how to simulate it: the time span, the kind of simulation, and which quantities to report. (Each
simulator below runs its own method, whatever the SED-ML names.)

The connector can search two public libraries:

- **[BioModels](https://www.biomodels.org/)**: curated models from the literature. Ids look like
  `BIOMD0000000012`.
- **[BioSimulations](https://biosimulations.org)**: *projects*, each bundling a model, its SED-ML,
  and usually the results its authors published. Ids are short names like `Lotka-Volterra-Andrews`.

When you run a published model, its SED-ML decides the time span, parameters and outputs. You choose
only which simulators run it.

## Simulators

A **simulator** is the program that calculates how the model changes over time. compose-api calls them
*solvers*. For published models it offers three, all of which integrate the model's equations
deterministically:

| Simulator | Method |
|---|---|
| COPASI | LSODA |
| Tellurium | CVODE |
| VCell | CVODE, or IDA when the model needs it |

If you don't name any, the model runs on all three. Running the same model on two simulators is a
good check that the answer doesn't depend on the tool, and compose-api compares their results for you
([Run a published model](guides/run-a-published-model.md#about-the-comparison)). Stochastic and
spatial simulation aren't offered for published models.

## Your own model: composites

compose-api also runs models built with **process-bigraph**, the modelling framework of the Vivarium
project. A process-bigraph model is called a **composite**: separate pieces of simulation code wired
together. Each piece is a **process**, which changes state over time, or a **step**, which computes
something once from its inputs. A composite is written down as a structured text file in JSON format,
with the extension `.pbg`. See [Your own model](guides/your-own-model.md).

## Runs, ids and results

A **run** (also called a **simulation**) is one model simulated once by one simulator. When Claude
starts one, compose-api gives it a **simulation id**, a number such as `14377`. Everything afterwards
uses that id: its status, its log of events, and its results.

A run **keeps going in the background**: starting one returns its id straight away, and the run
carries on on the cluster whether or not you're still in the chat. You (or Claude) check back with the
id. Running a published model on two simulators starts two runs, with two ids.

A run's **status** goes from `submitting` (accepted, not yet on the cluster) through waiting and
`running` to a final status, usually `completed` or `failed`. [All statuses](guides/check-on-a-run.md#is-it-finished).

A finished run's **results** are a set of files, delivered together as one `.zip` archive: tables of
numbers (CSV files), a plot description, and copies of the model and the simulation as they were run.
[Read results](guides/read-results.md) explains them.

## Public and private runs

compose-api decides who can see a run:

- A run you start through the connector belongs to your account and is **private**: only you (and
  compose-api's administrators) can see it, unless you ask for it to be public when you start it, or make it public later.
- A **public** run can be listed by anyone, and anyone can read and download its results. Runs other
  people made public, and runs started without any account (which the hosted connector never does), are
  public.
- Only a public run's results come with a **download link**: a link opened in a browser carries no
  sign-in, so a private run's link wouldn't open.

Every run started through the connector carries the label `viva-mcp`. See
[Privacy](reference/privacy.md).

## Glossary

Composite
: A process-bigraph model: processes and steps wired together, written as a JSON (`.pbg`) file.

compose-api
: The simulation service run by UConn Health that carries out everything the connector starts.

Connector
: An add-on that gives Claude extra tools. viva-mcp is one.

Dataset
: One of a run's files, listed on its own with a kind (table, log, input and so on) and a size: each
  result file, plus the run's input and the computing cluster's log of the job.

Environment
: A prepared software setup on the cluster that runs happen in, with a fixed set of installed packages.
  Each has a version, such as `registry_env@5`, recorded with every run.

JSON
: A common plain-text format for structured data, with names, values and lists in braces and brackets.

MCP
: Model Context Protocol, the open standard connectors use to talk to Claude.

OMEX (COMBINE archive)
: A `.zip`-based file that bundles a model with its SED-ML and other files. The standard way to share
  a complete simulation experiment.

Process, step
: The building blocks of a composite: a process changes state over time; a step computes something
  once from its inputs. Both are *classes*, pieces of code installed on the service.

Run, simulation
: One model simulated once by one simulator, identified by a simulation id.

SBML
: Systems Biology Markup Language, the standard file format for most published models.

SED-ML
: Simulation Experiment Description Markup Language: how to simulate a model (time span, kind of
  simulation, reported quantities). A model's SED-ML can define several **simulation tasks**, each a separate
  simulation.

Simulator (solver)
: The program that calculates how a model changes over time: COPASI, Tellurium or VCell.

SLURM
: The job scheduler on compose-api's computing cluster. Its name appears in a run's events.

Token
: A credential that proves who you are to compose-api, the thing a compose-api account sign-in
  produces. When you're signed in, the connector says `token_source: sign-in`.
