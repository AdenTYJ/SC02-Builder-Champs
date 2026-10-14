# SC02-Builder-Champs


# SET UP STEPS

### Requirements
- Python 3.14+ 
- UV package Manager
- Google Gemini API Key (Put in .env file)

### Setup Virtual Environment
- In your search bar, after installing python
    - ">select interpreter" > Python: Select        Interpreter
    - Create Virtual Environment
    - Quick Create
    - Copy the command to open your venv [for me (ON MAC) its (source "/Users/aokden/School Stuff/Year 1/SC02-Builder-Champs/.venv/bin/activate")]

### Setup UV manager
- Either install locally on your computer or just install in your venv
- Locally: Refer to documentation (https://docs.astral.sh/uv/getting-started/installation/)
- In Venv: pip install uv (assume you have pip install already)
- After installing, in terminal, enter and run "uv init"

### Setup Env File
- Copy .env.example to a .env file
- Fill in the API Keys

### Install all packages
#### MAKE SURE YOUR VENV IS UP
![Terminal Example](Files/image.png)
- In terminal, run "uv sync" - installs all needed libraries to your venv (MAKE SURE YOUR VENV IS RUNNING)

#### UV Cheatsheet
- uv run -> runs your selected file
- uv sync -> syncs your packages with the uv.lock file, similar to pip install requirements.txt, always run after removing/adding libraries and packages
- uv add ____package name____ -> basically pip install ____
- uv remove ____package name____ -> removes the selected package
- uv init -> initialises uv in your package
