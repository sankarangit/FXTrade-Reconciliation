# Local Help

## Activate the environment

```powershell
cd D:\ICICI-NRI-AC\AQ100\FXTrade-Reconciliation
.\.venv\Scripts\Activate.ps1
```

If activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## Install or refresh libraries

```powershell
python -m pip install -r requirements.txt
```

## Start the application

```powershell
streamlit run app.py
```

Open `http://localhost:8501`. Press `Ctrl+C` in the terminal to stop it.

## Run tests

```powershell
python -m pytest -q
```

## GitHub commands

```powershell
git init
git add .
git status
git commit -m "Build FX trade reconciliation multi-agent demo"
git branch -M main
git remote add origin https://github.com/YOUR-USER/YOUR-REPOSITORY.git
git push -u origin main
```

The `.gitignore` excludes `.env`, the virtual environment, SQLite state and generated FAISS files.

