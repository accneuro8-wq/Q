"""
VerAntiLeak Telegram Bot — Полностью готовая сборка
Зависимости: pip install pyTelegramBotAPI supabase requests flask gunicorn
"""

from __future__ import annotations

import base64
import io
import logging
import os
import re
import shutil
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests
import telebot
from supabase import Client, create_client
from flask import Flask
from threading import Thread

# =============================================================================
# ИНИЦИАЛИЗАЦИЯ ВЕБ-СЕРВЕРА ДЛЯ ПОДДЕРЖАНИЯ ОНЛАЙНА 24/7
# =============================================================================
app = Flask('')

@app.route('/')
def home():
    return "VerAntiLeak Bot Status: ONLINE"

def run_web():
    app.run(host='0.0.0.0', port=8080)

# =============================================================================
# ЖЕСТКО ПРОПИСАННЫЕ НАСТРОЙКИ (ВСЕ ТВОИ ДАННЫЕ УЖЕ ВСТАВЛЕНЫ)
# =============================================================================

# 1. Токен твоего Telegram-бота
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8818401041:AAEbFonu7LazTgIXEpZ3nw3IgjLCOwBObww")

# 2. Твой числовой Telegram ID
MY_TELEGRAM_ID = int(os.getenv("MY_TELEGRAM_ID", "7963285687"))

# 3. URL Supabase (взят из твоих настроек)
SUPABASE_URL = os.getenv("SUPABASE_URL", "https://afxthhtfjjghapqmsqgb.supabase.co")

# 4. Твой секретный ключ Supabase (sb_secret)
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "sb_secret_QQmg5K6P8-sDnVLBm0UTjg_Wf3ZcEal")

# 5. Твой Personal Access Token от GitHub
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "Ghp_kTyfny7uc6ZaC3w02DNXKp3iKCVmoc4K4vYo")

# 6. Путь к твоему репозиторию
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "accneuro8-wq/Q")


GITHUB_TIMEOUT_SECONDS = int(os.getenv("GITHUB_TIMEOUT_SECONDS", "1200"))
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "10"))

WORKFLOW_PATH = ".github/workflows/verantileak.yml"
DISPATCH_EVENT = "verantileak_obfuscate"
MAX_JAR_SIZE = 20 * 1024 * 1024  # 20 МБ

# Скрипт автоматического создания воркфлоу ProGuard
WORKFLOW_YAML = r"""name: VerAntiLeak Obfuscation
run-name: VerAntiLeak ${{ github.event.client_payload.job_id }}

on:
  repository_dispatch:
    types: [verantileak_obfuscate]

permissions:
  contents: read
  actions: write

jobs:
  obfuscate:
    runs-on: ubuntu-latest
    timeout-minutes: 15
    steps:
      - name: Checkout private repository
        uses: actions/checkout@v4

      - name: Set up Java
        uses: actions/setup-java@v4
        with:
          distribution: temurin
          java-version: '21'

      - name: Download ProGuard
        shell: bash
        run: |
          set -euo pipefail
          curl -fL --retry 3 \
            -o /tmp/proguard.zip \
            https://github.com/Guardsquare/proguard/releases/download/v7.6.1/proguard-7.6.1.zip
          unzip -q /tmp/proguard.zip -d /tmp
          chmod +x /tmp/proguard-7.6.1/bin/proguard.sh

      - name: Obfuscate JAR
        shell: bash
        env:
          INPUT_PATH: ${{ github.event.client_payload.input_path }}
          OUTPUT_NAME: ${{ github.event.client_payload.output_name }}
        run: |
          set -euo pipefail
          test -f "$INPUT_PATH"
          mkdir -p result
          cat > /tmp/proguard.pro <<EOF
          -injars '$INPUT_PATH'
          -outjars 'result/$OUTPUT_NAME'
          -dontshrink
          -dontoptimize
          -dontpreverify
          -dontwarn
          -ignorewarnings
          -keepattributes *Annotation*,Signature,InnerClasses,EnclosingMethod,Exceptions,SourceFile,LineNumberTable
          -adaptclassstrings
          -adaptresourcefilecontents **.json,**.toml,META-INF/services/**
          -keepclasseswithmembers public class * {
              public static void main(java.lang.String[]);
          }
          -keepclassmembers enum * {
              public static **[] values();
              public static ** valueOf(java.lang.String);
          }
          -keepclassmembers class * implements java.io.Serializable {
              static final long serialVersionUID;
              private static final java.io.ObjectStreamField[] serialPersistentFields;
              private void writeObject(java.io.ObjectOutputStream);
              private void readObject(java.io.ObjectInputStream);
              java.lang.Object writeReplace();
              java.lang.Object readResolve();
          }
          EOF
          /tmp/proguard-7.6.1/bin/proguard.sh @/tmp/proguard.pro
          test -s "result/$OUTPUT_NAME"

      - name: Upload protected JAR
        uses: actions/upload-artifact@v4
        with:
          name: verantileak-${{ github.event.client_payload.job_id }}
          path: result/${{ github.event.client_payload.output_name }}
          if-no-files-found: error
          retention-days: 1
"""

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(threadName)s | %(message)s",
)
log = logging.getLogger("verantileak")

def validate_config() -> None:
    errors: list[str] = []
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN.startswith("PASTE_"):
        errors.append("TELEGRAM_BOT_TOKEN")
    if MY_TELEGRAM_ID <= 0:
        errors.append("MY_TELEGRAM_ID")
    if not SUPABASE_KEY or SUPABASE_KEY.startswith("PASTE_"):
        errors.append("SUPABASE_KEY")
    if not GITHUB_TOKEN or GITHUB_TOKEN == "GITHUB_TOKEN":
        errors.append("GITHUB_TOKEN")
    if not re.fullmatch(r"[^/\s]+/[^/\s]+", GITHUB_REPOSITORY):
        errors.append("GITHUB_REPOSITORY")
    if errors:
        raise RuntimeError("Настройки не заполнены корректно: " + ", ".join(errors))

class GitHubClient:
    def __init__(self, token: str, repository: str) -> None:
        self.repository = repository
        self.base = f"https://api.github.com/repos/{repository}"
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "VerAntiLeak-Telegram-Bot/1.0",
            }
        )

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        response = self.session.request(method, url, timeout=60, **kwargs)
        if not response.ok:
            body = response.text[:1000]
            raise RuntimeError(f"GitHub API Error {method} {url}: {response.status_code}: {body}")
        return response

    def get_default_branch(self) -> str:
        return self._request("GET", self.base).json()["default_branch"]

    def ensure_workflow(self) -> None:
        url = f"{self.base}/contents/{WORKFLOW_PATH}"
        response = self.session.get(url, timeout=60)
        if response.status_code == 200:
            log.info("GitHub workflow файл уже существует.")
            return
        
        payload = {
            "message": "Add VerAntiLeak obfuscation workflow",
            "content": base64.b64encode(WORKFLOW_YAML.encode("utf-8")).decode("ascii"),
            "branch": self.get_default_branch(),
        }
        self._request("PUT", url, json=payload)
        log.info("Успешно создан новый GitHub workflow файл.")
        time.sleep(5)

    def upload_input(self, local_path: Path, job_id: str) -> tuple[str, str]:
        repo_path = f"verantileak-input/{job_id}.jar"
        content = base64.b64encode(local_path.read_bytes()).decode("ascii")
        payload = {
            "message": f"VerAntiLeak input {job_id}",
            "content": content,
            "branch": self.get_default_branch(),
        }
        data = self._request("PUT", f"{self.base}/contents/{repo_path}", json=payload).json()
        return repo_path, data["content"]["sha"]

    def delete_input(self, repo_path: str, sha: str, job_id: str) -> None:
        payload = {
            "message": f"Remove VerAntiLeak input {job_id}",
            "sha": sha,
            "branch": self.get_default_branch(),
        }
        self._request("DELETE", f"{self.base}/contents/{repo_path}", json=payload)

    def dispatch(self, job_id: str, input_path: str, output_name: str) -> None:
        payload = {
            "event_type": DISPATCH_EVENT,
            "client_payload": {
                "job_id": job_id,
                "input_path": input_path,
                "output_name": output_name,
            },
        }
        self._request("POST", f"{self.base}/dispatches", json=payload)

    def wait_for_artifact(self, job_id: str, destination_zip: Path) -> int:
        deadline = time.monotonic() + GITHUB_TIMEOUT_SECONDS
        expected_title = f"VerAntiLeak {job_id}"
        expected_artifact = f"verantileak-{job_id}"
        run_id: int | None = None

        while time.monotonic() < deadline:
            runs = self._request(
                "GET",
                f"{self.base}/actions/workflows/verantileak.yml/runs",
                params={"event": "repository_dispatch", "per_page": 50},
            ).json().get("workflow_runs", [])

            matching = [r for r in runs if r.get("display_title") == expected_title]
            if matching:
                run = max(matching, key=lambda r: r.get("run_number", 0))
                run_id = int(run["id"])
                status = run.get("status")
                conclusion = run.get("conclusion")
                log.info("Статус сборки GitHub %s: run=%s status=%s", job_id, run_id, status)
                
                if status == "completed" and conclusion != "success":
                    raise RuntimeError(f"Сборка GitHub завершилась неудачно: {conclusion}")
                if status == "completed" and conclusion == "success":
                    artifacts = self._request("GET", f"{self.base}/actions/runs/{run_id}/artifacts").json().get("artifacts", [])
                    artifact = next((a for a in artifacts if a.get("name") == expected_artifact), None)
                    if artifact is None:
                        raise RuntimeError("Воркфлоу завершен, но артефакт .jar не был сгенерирован.")
                    
                    archive = self._request("GET", artifact["archive_download_url"], allow_redirects=True).content
                    destination_zip.write_bytes(archive)
                    return run_id

            time.sleep(POLL_INTERVAL_SECONDS)
        raise TimeoutError("Истекло время ожидания ответа от компилятора GitHub Actions.")

validate_config()
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
github = GitHubClient(GITHUB_TOKEN, GITHUB_REPOSITORY)
bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN, threaded=True, num_threads=8)
workflow_lock = threading.Lock()
workflow_ready = False

def ensure_workflow_once() -> None:
    global workflow_ready
    if workflow_ready:
        return
    with workflow_lock:
        if not workflow_ready:
            github.ensure_workflow()
            workflow_ready = True

def normalize_username(value: str) -> str:
    return value.strip().lstrip("@").lower()

def has_access(username: str | None) -> bool:
    if not username:
        return False
    normalized = normalize_username(username)
    result = (
        supabase.table("allowed_users")
        .select("id,username,active")
        .eq("username", normalized)
        .eq("active", True)
        .limit(1)
        .execute()
    )
    return bool(result.data)

def allow_username(username: str) -> None:
    normalized = normalize_username(username)
    existing = supabase.table("allowed_users").select("id").eq("username", normalized).limit(1).execute()
    if existing.data:
        supabase.table("allowed_users").update({"active": True}).eq("id", existing.data[0]["id"]).execute()
    else:
        supabase.table("allowed_users").insert({"username": normalized, "active": True}).execute()

@bot.message_handler(commands=["start", "help"])
def start_handler(message: telebot.types.Message) -> None:
    bot.reply_to(
        message,
        "Привет! Отправь мне Java-мод в формате .jar. Бот автоматически загрузит его в приватный репозиторий GitHub, обфусцирует через ProGuard и вернет защищенную версию.",
    )

@bot.message_handler(commands=["allow"])
def allow_handler(message: telebot.types.Message) -> None:
    if message.from_user is None or message.from_user.id != MY_TELEGRAM_ID:
        bot.reply_to(message, "❌ Эта команда доступна только админу бота.")
        return

    parts = (message.text or "").split(maxsplit=1)
    if len(parts) != 2 or not re.fullmatch(r"@?[A-Za-z0-9_]{5,32}", parts[1].strip()):
        bot.reply_to(message, "Пример использования: /allow @username")
        return

    username = normalize_username(parts[1])
    try:
        allow_username(username)
        bot.reply_to(message, f"✅ Доступ для пользователя @{username} успешно активирован.")
    except Exception:
        log.exception("Ошибка добавления в Supabase")
        bot.reply_to(message, "❌ Не удалось сохранить изменения в базе данных.")

def safe_output_name(original_name: str) -> str:
    stem = Path(original_name).stem
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "mod"
    return f"{stem}-protected.jar"

def extract_result_jar(archive_path: Path, output_dir: Path) -> Path:
    with zipfile.ZipFile(archive_path) as archive:
        jar_members = [i for i in archive.infolist() if not i.is_dir() and i.filename.lower().endswith(".jar")]
        if not jar_members:
            raise RuntimeError("В архиве артефактов отсутствует файл .jar")
        member = jar_members[0]
        target = output_dir / Path(member.filename).name
        with archive.open(member) as source, target.open("wb") as destination:
            shutil.copyfileobj(source, destination)
        return target

@bot.message_handler(content_types=["document"])
def document_handler(message: telebot.types.Message) -> None:
    document = message.document
    if document is None:
        return

    filename = document.file_name or "file.jar"
    if not filename.lower().endswith(".jar"):
        bot.reply_to(message, "❌ Ошибка: бот обрабатывает только .jar файлы.")
        return

    try:
        if not has_access(message.from_user.username if message.from_user else None):
            bot.reply_to(message, "❌ У вас нет прав для использования этого обфускатора.")
            return
    except Exception:
        log.exception("Ошибка авторизации через Supabase")
        bot.reply_to(message, "❌ Ошибка базы данных при проверке подписки.")
        return

    if document.file_size and document.file_size > MAX_JAR_SIZE:
        bot.reply_to(message, "❌ Размер файла превышает лимит в 20 МБ.")
        return

    status = bot.reply_to(message, "⏳ Файл успешно загружен. Отправляю задачу на сервер сборки GitHub Actions…")
    job_id = uuid.uuid4().hex
    repo_path: str | None = None
    repo_sha: str | None = None
    run_completed = False

    try:
        ensure_workflow_once()
        with tempfile.TemporaryDirectory(prefix="verantileak_") as tmp:
            temp_dir = Path(tmp)
            input_path = temp_dir / "input.jar"
            archive_path = temp_dir / "artifact.zip"

            file_info = bot.get_file(document.file_id)
            downloaded = bot.download_file(file_info.file_path)
            input_path.write_bytes(downloaded)

            output_name = safe_output_name(filename)
            repo_path, repo_sha = github.upload_input(input_path, job_id)
            github.dispatch(job_id, repo_path, output_name)

            bot.edit_message_text(
                "⏳ Обфускация ProGuard запущена в облаке GitHub. Ожидайте готовности (1-3 мин)…",
                chat_id=status.chat.id,
                message_id=status.message_id,
            )

            github.wait_for_artifact(job_id, archive_path)
            run_completed = True
            result_jar = extract_result_jar(archive_path, temp_dir)

            with result_jar.open("rb") as jar_file:
                bot.send_document(
                    message.chat.id,
                    jar_file,
                    visible_file_name=output_name,
                    caption="✅ Обфускация завершена! Ваш защищенный файл VerAntiLeak готов к работе.",
                    reply_to_message_id=message.message_id,
                )

            try:
                bot.delete_message(status.chat.id, status.message_id)
            except Exception:
                pass

    except TimeoutError:
        bot.reply_to(message, f"❌ Превышено время ожидания компиляции. ID сессии: {job_id}")
    except Exception as exc:
        log.exception("Критическая ошибка компиляции")
        bot.reply_to(message, f"❌ Произошла ошибка компиляции. Проверьте логи репозитория. ID: {job_id}\nОшибка: {str(exc)[:200]}")
    finally:
        if run_completed and repo_path and repo_sha:
            try:
                github.delete_input(repo_path, repo_sha, job_id)
            except Exception:
                log.exception("Не удалось удалить временный файл из репозитория")

@bot.message_handler(func=lambda _message: True)
def fallback_handler(message: telebot.types.Message) -> None:
    bot.reply_to(message, "Пожалуйста, отправьте валидный Java-мод в формате .jar.")

def main() -> None:
    ensure_workflow_once()
    log.info("Бот VerAntiLeak успешно инициализирован.")
    
    # Запускаем Flask веб-сервер в фоновом потоке
    Thread(target=run_web).start()
    
    bot.infinity_polling(
        timeout=30,
        long_polling_timeout=30,
        skip_pending=True,
        allowed_updates=["message"],
    )

if __name__ == "__main__":
    main()