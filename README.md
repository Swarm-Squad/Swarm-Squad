<div align="center">
   <a href="https://github.com/Sang-Buster/Swarm-Squad">
      <img src="https://raw.githubusercontent.com/Swarm-Squad/Swarm-Squad/refs/heads/main/src/swarm_squad/assets/favicon.png" width=20% alt="logo">
   </a>   
   <h1>Swarm Squad</h1>
   <h5>A simulation framework for multi-agent systems.</h5>
   <p align="center">
   <a href="https://swarm-squad.com/">
      <img src="https://img.shields.io/badge/Web-282c34?style=for-the-badge&logoColor=white" />
   </a>&nbsp;&nbsp;
   <a href="https://swarm-squad.com/docs">
      <img src="https://img.shields.io/badge/Doc-282c34?style=for-the-badge&logoColor=white" />
   </a>&nbsp;&nbsp;
   <a href="https://swarm-squad.com/docs/gallery/#swarm-squad">
      <img src="https://img.shields.io/badge/Demo-282c34?style=for-the-badge&logoColor=white" />
   </a>
   </p>
</div>

---

<div align="center">
  <h2>✨ Key Features</h2>
</div>

<table align="center">
  <tr>
    <td><img src="https://raw.githubusercontent.com/Swarm-Squad/Swarm-Squad/refs/heads/main/src/swarm_squad/assets/screenshots/home.png" /></td>
    <td><img src="https://raw.githubusercontent.com/Swarm-Squad/Swarm-Squad/refs/heads/main/src/swarm_squad/assets/screenshots/nav.png" /></td>
  </tr>
  <tr>
    <td><img src="https://raw.githubusercontent.com/Swarm-Squad/Swarm-Squad/refs/heads/main/src/swarm_squad/assets/screenshots/map.png" /></td>
    <td><img src="https://raw.githubusercontent.com/Swarm-Squad/Swarm-Squad/refs/heads/main/src/swarm_squad/assets/screenshots/data.png" /></td>
  </tr>
</table>

- 🤖 **Agent Simulation:** Simulates multiple agents in a shared environment.
- 📈 **Scalability:** Handles large-scale agent simulations efficiently.
- ✅ **Behavior Specs:** Define and test agent behavior against expected outcomes.
- 🌍 **Environment Modeling:** Build and manage physical or virtual environments.
- 📊 **Analytics:** Collect metrics on speed, coordination, and performance.
- ⚙️ **Customizable:** Easily extend agents, environments, and evaluation logic.
- 🗺️ **Visualization:** Real-time views and post-run reports of simulations.
- 🧰 **Tool Integration:** Connect with RL libraries, protocols, or visual tools.
- 🚘 **Versatile Agents:** Supports robots, drones, and autonomous vehicles.

---

<div align="center">
  <h2>🚀 Getting Started</h2>
</div>

It is recommended to use [uv](https://docs.astral.sh/uv/getting-started/installation/) to create a virtual environment and install the following package.

```bash
uv pip install swarm-squad
```

To run the application, simply type:

```bash
swarm-squad
# or
swarm-squad --help
```

---

<div align="center">
  <h2>🛰️ Simulation Scenarios</h2>
</div>

Start the web app with `swarm-squad`, then run a scenario in a second terminal and watch it on the
map. Each scenario lives in its own package under `src/swarm_squad/scripts/` and takes its parameters
as flags (`swarm-squad run <scenario> --help`). Starting a scenario clears whatever the previous one
published, so every page shows only the run in progress.

```bash
swarm-squad list                                        # boids, formation, sentinel
swarm-squad run boids --boids 80 --cohesion 0.5         # 3D flocking with live sliders
swarm-squad run formation --threshold 0.9               # communication-aware formation control
swarm-squad run sentinel                                # a formation under GNSS spoofing and jamming
swarm-squad run boids --headless --duration 60 --seed 1 # no matplotlib window, just the web app
```

**Sentinel** flies ten quadrotors in formation over the Embry-Riddle campus while some of them are
GNSS-spoofed or fly through a jamming zone. Three LLM agents (served by [Ollama](https://ollama.com/))
watch the telemetry, talk to each other, and flag vehicles they no longer trust. The map shows each
vehicle's true status, the agents' flags, the spoofed GNSS position and the jamming zone; the chat, log
and plot pages follow the agents' messages, the fault timeline and the per-window features.

```bash
# Simulate datasets of episodes
swarm-squad run sentinel generate --episodes 300 --seed 0 --name train
swarm-squad run sentinel generate --episodes 50 --seed 1 --vehicles 16 --spoof-rate 0.5 1.0 --name gen16

# Run the LLM supervisors over them (resumable; point OLLAMA_API_URL at a GPU machine for large runs)
ollama pull llama3.2:3b-instruct-q4_K_M && ollama pull nomic-embed-text
swarm-squad run sentinel supervise --name train --workers 4

# Replay any episode in the web app
swarm-squad run sentinel replay 12 --name train --speed 2
```

`experiments/sentinel/` holds the classification study built on these datasets (does the language
channel help identify compromised vehicles?). `uv run python experiments/sentinel/run.py` reproduces
every table and figure into `experiments/sentinel/results/`.

---

<div align="center">
  <h2>👨‍💻 Development Setup</h2>
</div>

1. **Clone the repository and navigate to project folder:**

   ```bash
   git clone https://github.com/Sang-Buster/Swarm-Squad
   cd Swarm-Squad
   ```

2. **Install uv first:**

   ```bash
   # macOS/Linux
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

   ```powershell
   # Windows
   powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

3. **Install the required packages:**
   **Option 1 (recommended):** Synchronizes environment with dependencies in pyproject.toml and uv.lock

   ```bash
   uv sync
   source .venv/bin/activate # .venv\Scripts\activate for Windows
   ```

   **Option 2 (manual):** Manual editable installation without referencing lockfile

   ```bash
   uv venv --python 3.11 # Create virtual environment
   source .venv/bin/activate # .venv\Scripts\activate for Windows
   uv pip install -e .
   ```

4. **Set up environment variables:**

   ```bash
   # Copy the example environment file
   cp .env.example .env
   ```

   - You can get a `MAPBOX_ACCESS_TOKEN` by signing up at https://www.mapbox.com/
   - Update the `OLLAMA_API_URL` if your Ollama instance is running on a different address
   - Update the `DATABASE_PATH` if you want a database other than `~/.swarm_squad/swarm_squad.db`
   - Set `SENTINEL_DIR=experiments/sentinel` to keep sentinel datasets and results in the repository

5. **Install ruff and pre-commit:**

   ```bash
   uv pip install ruff pre-commit
   ```

   - `ruff` is a super fast Python linter and formatter.
   - `pre-commit` helps maintain code quality by running automated checks before commits are made.

6. **Install git hooks:**

   ```bash
   pre-commit install --install-hooks
   ```

   These hooks perform different checks at various stages:

   - `commit-msg`: Ensures commit messages follow the conventional format
   - `pre-commit`: Runs Ruff linting and formatting checks before each commit
   - `pre-push`: Performs final validation before pushing to remote

7. **Code Linting & Formatting:**

   ```bash
   ruff check --fix
   ruff check --select I --fix
   ruff format
   ```

8. **Run the tests:**

   ```bash
   uv run pytest               # everything
   uv run pytest -m "not slow" # skip the end-to-end analysis test
   ```

9. **Run the application:**
   ```bash
   uv run swarm-squad
   ```

---

<div align="center">
  <h2>📝 File Structure</h2>
</div>

```text
📂Swarm Squad
 ┣ 📂src                         // Source Code
 ┃ ┗ 📦swarm_squad                  //
 ┃ ┃ ┣ 📂assets                     // Static assets (CSS, images, favicon, etc.)
 ┃ ┃ ┃ ┣ 📂css                      // CSS files
 ┃ ┃ ┃ ┣ 📂js                       // JavaScript files
 ┃ ┃ ┃ ┣ 📂models                   // Model files
 ┃ ┃ ┃ ┣ 📄favicon.ico              // Favicon
 ┃ ┃ ┃ ┗ 📄favicon.png              // Favicon
 ┃ ┃ ┣ 📂cli                        // CLI commands
 ┃ ┃ ┣ 📂components                 // Reusable UI components
 ┃ ┃ ┣ 📂data                       // Store schema guide
 ┃ ┃ ┣ 📂pages                      // Page components and routing
 ┃ ┃ ┣ 📂scripts                    // Simulation scenarios (boids, formation, sentinel/)
 ┃ ┃ ┣ 📂utils                      // Logger, map loader, WebSocket server
 ┃ ┃ ┣ 📄app.py                     // Entry point
 ┃ ┃ ┣ 📄config.py                  // Settings read from .env
 ┃ ┃ ┣ 📄core.py                    // Dash app core
 ┃ ┃ ┗ 📄store.py                   // SQLite store shared by simulations and pages
 ┣ 📂experiments
 ┃ ┗ 📂sentinel                    // Classification study, results and report
 ┣ 📂tests                       // Pytest suite
 ┣ 📄.env.example                // Template for environment variables
 ┣ 📄.gitignore                  // Git ignore patterns (env, cache, database)
 ┣ 📄.pre-commit-config.yaml     // Pre-commit hooks (ruff, commit message)
 ┣ 📄.python-version             // Python version
 ┣ 📄LICENSE                     // MIT License
 ┣ 📄README.md                   // Project documentation
 ┣ 📄pyproject.toml              // Project configuration
 ┗ 📄uv.lock                     // Lock file
```
