"""
VerAntiLeak Telegram Bot

Зависимости (установить один раз):
    pip install pyTelegramBotAPI supabase requests flask gunicorn

Перед запуском заполните настройки в секции «НАСТРОЙКИ» ниже
или задайте одноимённые переменные окружения.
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

# Добавлено для поддержки работы 24/7 на бесплатных хостингах
from flask import Flask
from threading import Thread

# =============================================================================
# ИНИЦИАЛИЗАЦИЯ ВЕБ-СЕРВЕРА (Для Render / Koyeb)
# =============================================================================
app = Flask('')

@app.route('/')
def home():
    return "VerAntiLeak Bot Status: ONLINE"

def run_web():
    # Запускаем сервер на порту 8080 (стандарт для большинства облачных хостингов)
    app.run(host='0.0.0.0', port=8080)

# =============================================================================
# НАСТРОЙКИ — ВСТАВЬТЕ СВОИ ДАННЫЕ ЗДЕСЬ ИЛИ В ПЕРЕМЕННЫЕ ОБЛАКА (RECOMMENDED)
# =============================================================================

# 1. Токен Telegram-бота из @BotFather.[span_1](start_span)[span_1](end_span)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "PASTE_TELEGRAM_BOT_TOKEN_HERE")[span_2](start_span)[span_2](end_span)

# 2. Ваш числовой Telegram ID. Его можно узнать у @userinfobot.[span_3](start_span)[span_3](end_span)
# В переменной окружения MY_TELEGRAM_ID должно быть только число.[span_4](start_span)[span_4](end_span)
MY_TELEGRAM_ID = int(os.getenv("MY_TELEGRAM_ID", "0"))[span_5](start_span)[span_5](end_span)

# 3. URL Supabase уже указан по вашему требованию.[span_6](start_span)[span_6](end_span)
SUPABASE_URL = os.getenv(
    "SUPABASE_URL", "https://afxthhtfjjghapqmsqgb.supabase.co"
)[span_7](start_span)[span_7](end_span)

# 4. Вставьте Supabase service_role key (предпочтительно) либо anon key.[span_8](start_span)[span_8](end_span)
SUPABASE_KEY = os.getenv("SUPABASE_KEY", "PASTE_SUPABASE_KEY_HERE")[span_9](start_span)[span_9](end_span)

# 5. Fine-grained GitHub token для ПРИВАТНОГО репозитория.[span_10](start_span)[span_10](end_span)
# Нужны права: Contents — Read and write; Actions — Read and write.[span_11](start_span)[span_11](end_span)
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "GITHUB_TOKEN")[span_12](start_span)[span_12](end_span)

# 6. Репозиторий строго в формате OWNER/REPOSITORY, без URL.[span_13](start_span)[span_13](end_span)
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "OWNER/REPOSITORY")[span_14](start_span)[span_14](end_span)

# Максимальное ожидание GitHub Actions: 20 минут.[span_15](start_span)[span_15](end_span)
GITHUB_TIMEOUT_SECONDS = int(os.getenv("GITHUB_TIMEOUT_SECONDS", "1200"))[span_16](start_span)[span_16](end_span)
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "10"))[span_17](start_span)[span_17](end_span)

WORKFLOW_PATH = ".github/workflows/verantileak.yml[span_18](start_span)"[span_18](end_span)
DISPATCH_EVENT = "verantileak_obfuscate[span_19](start_span)"[span_19](end_span)
MAX_JAR_SIZE = 20 * 1024 * 1024  # стандартный Bot API обычно скачивает до 20 МБ[span_20](start_span)[span_20](end_span)


# Workflow создаётся автоматически. Он берёт JAR из client_payload.input_path,[span_21](start_span)[span_21](end_span)
# запускает ProGuard и публикует результат как ZIP-артефакт GitHub Actions.[span_22](start_span)[span_22](end_span)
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
""[span_23](start_span)"[span_23](end_span)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(threadName)s | %(message)s",
)[span_24](start_span)[span_24](end_span)
log = logging.getLogger("verantileak")[span_25](start_span)[span_25](end_span)


def validate_config() -> None:
    """Останавливает запуск с понятной ошибкой, если настройки не заполнены."""
    errors: list[str] = [][span_26](start_span)[span_26](end_span)
    if not TELEGRAM_BOT_TOKEN or TELEGRAM_BOT_TOKEN.startswith("PASTE_"):[span_27](start_span)[span_27](end_span)
        errors.append("TELEGRAM_BOT_TOKEN")[span_28](start_span)[span_28](end_span)
    if MY_TELEGRAM_ID <= 0:[span_29](start_span)[span_29](end_span)
        errors.append("MY_TELEGRAM_ID")[span_30](start_span)[span_30](end_span)
    if not SUPABASE_KEY or SUPABASE_KEY.startswith("PASTE_"):[span_31](start_span)[span_31](end_span)
        errors.append("SUPABASE_KEY")[span_32](start_span)[span_32](end_span)
    if not GITHUB_TOKEN or GITHUB_TOKEN == "GITHUB_TOKEN":[span_33](start_span)[span_33](end_span)
        errors.append("GITHUB_TOKEN")[span_34](start_span)[span_34](end_span)
    if not re.fullmatch(r"[^/\s]+/[^/\s]+", GITHUB_REPOSITORY):[span_35](start_span)[span_35](end_span)
        errors.append("GITHUB_REPOSITORY (нужен формат OWNER/REPOSITORY)")[span_36](start_span)[span_36](end_span)
    if errors:[span_37](start_span)[span_37](end_span)
        raise RuntimeError("Заполните настройки: " + ", ".join(errors))[span_38](start_span)[span_38](end_span)


class GitHubClient:
    """Минимальный клиент GitHub REST API с проверкой всех ответов."""

    def __init__(self, token: str, repository: str) -> None:[span_39](start_span)[span_39](end_span)
        self.repository = repository[span_40](start_span)[span_40](end_span)
        self.base = f"https://api.github.com/repos/{repository}[span_41](start_span)"[span_41](end_span)
        self.session = requests.Session()[span_42](start_span)[span_42](end_span)
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "VerAntiLeak-Telegram-Bot/1.0",
            }
        )[span_43](start_span)[span_43](end_span)

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:[span_44](start_span)[span_44](end_span)
        response = self.session.request(method, url, timeout=60, **kwargs)[span_45](start_span)[span_45](end_span)
        if not response.ok:[span_46](start_span)[span_46](end_span)
            body = response.text[:1000][span_47](start_span)[span_47](end_span)
            raise RuntimeError(
                f"GitHub API {method} {url}: HTTP {response.status_code}: {body}"
            )[span_48](start_span)[span_48](end_span)
        return response[span_49](start_span)[span_49](end_span)

    def get_default_branch(self) -> str:[span_50](start_span)[span_50](end_span)
        return self._request("GET", self.base).json()["default_branch"][span_51](start_span)[span_51](end_span)

    def ensure_workflow(self) -> None:
        """Создаёт встроенный workflow только если файла ещё нет."""
        url = f"{self.base}/contents/{WORKFLOW_PATH}[span_52](start_span)"[span_52](end_span)
        response = self.session.get(url, timeout=60)[span_53](start_span)[span_53](end_span)
        if response.status_code == 200:[span_54](start_span)[span_54](end_span)
            log.info("GitHub workflow уже существует: %s", WORKFLOW_PATH)[span_55](start_span)[span_55](end_span)
            return[span_56](start_span)[span_56](end_span)
        if response.status_code != 404:[span_57](start_span)[span_57](end_span)
            raise RuntimeError(
                f"Не удалось проверить workflow: HTTP {response.status_code}: "
                f"{response.text[:1000]}"
            )[span_58](start_span)[span_58](end_span)

        payload = {
            "message": "Add VerAntiLeak obfuscation workflow",
            "content": base64.b64encode(WORKFLOW_YAML.encode("utf-8")).decode("ascii"),
            "branch": self.get_default_branch(),
        }[span_59](start_span)[span_59](end_span)
        self._request("PUT", url, json=payload)[span_60](start_span)[span_60](end_span)
        log.info("Создан GitHub workflow: %s", WORKFLOW_PATH)[span_61](start_span)[span_61](end_span)
        # GitHub требуется немного времени, чтобы зарегистрировать новый workflow.[span_62](start_span)[span_62](end_span)
        time.sleep(5)[span_63](start_span)[span_63](end_span)

    def upload_input(self, local_path: Path, job_id: str) -> tuple[str, str]:
        """Загружает JAR в приватный репозиторий. Возвращает path и blob SHA."""
        repo_path = f"verantileak-input/{job_id}.jar[span_64](start_span)"[span_64](end_span)
        content = base64.b64encode(local_path.read_bytes()).decode("ascii")[span_65](start_span)[span_65](end_span)
        payload = {
            "message": f"VerAntiLeak input {job_id}",
            "content": content,
            "branch": self.get_default_branch(),
        }[span_66](start_span)[span_66](end_span)
        data = self._request(
            "PUT", f"{self.base}/contents/{repo_path}", json=payload
        ).json()[span_67](start_span)[span_67](end_span)
        return repo_path, data["content"]["sha"][span_68](start_span)[span_68](end_span)

    def delete_input(self, repo_path: str, sha: str, job_id: str) -> None:[span_69](start_span)[span_69](end_span)
        payload = {
            "message": f"Remove VerAntiLeak input {job_id}",
            "sha": sha,
            "branch": self.get_default_branch(),
        }[span_70](start_span)[span_70](end_span)
        self._request("DELETE", f"{self.base}/contents/{repo_path}", json=payload)[span_71](start_span)[span_71](end_span)

    def dispatch(self, job_id: str, input_path: str, output_name: str) -> None:[span_72](start_span)[span_72](end_span)
        payload = {
            "event_type": DISPATCH_EVENT,
            "client_payload": {
                "job_id": job_id,
                "input_path": input_path,
                "output_name": output_name,
            },
        }[span_73](start_span)[span_73](end_span)
        self._request("POST", f"{self.base}/dispatches", json=payload)[span_74](start_span)[span_74](end_span)

    def wait_for_artifact(self, job_id: str, destination_zip: Path) -> int:
        """Ждёт конкретный run по run-name и скачивает его ZIP-артефакт."""
        deadline = time.monotonic() + GITHUB_TIMEOUT_SECONDS[span_75](start_span)[span_75](end_span)
        expected_title = f"VerAntiLeak {job_id}[span_76](start_span)"[span_76](end_span)
        expected_artifact = f"verantileak-{job_id}[span_77](start_span)"[span_77](end_span)
        run_id: int | None = None[span_78](start_span)[span_78](end_span)

        while time.monotonic() < deadline:[span_79](start_span)[span_79](end_span)
            runs = self._request(
                "GET",
                f"{self.base}/actions/workflows/verantileak.yml/runs",
                params={"event": "repository_dispatch", "per_page": 50},
            ).json().get("workflow_runs", [])[span_80](start_span)[span_80](end_span)

            matching = [r for r in runs if r.get("display_title") == expected_title][span_81](start_span)[span_81](end_span)
            if matching:[span_82](start_span)[span_82](end_span)
                run = max(matching, key=lambda r: r.get("run_number", 0))[span_83](start_span)[span_83](end_span)
                run_id = int(run["id"])[span_84](start_span)[span_84](end_span)
                status = run.get("status")[span_85](start_span)[span_85](end_span)
                conclusion = run.get("conclusion")[span_86](start_span)[span_86](end_span)
                log.info("Job %s: run=%s status=%s", job_id, run_id, status)[span_87](start_span)[span_87](end_span)
                if status == "completed" and conclusion != "success":[span_88](start_span)[span_88](end_span)
                    raise RuntimeError(
                        f"GitHub Actions завершился со статусом: {conclusion}"
                    )[span_89](start_span)[span_89](end_span)
                if status == "completed" and conclusion == "success":[span_90](start_span)[span_90](end_span)
                    artifacts = self._request(
                        "GET", f"{self.base}/actions/runs/{run_id}/artifacts"
                    ).json().get("artifacts", [])[span_91](start_span)[span_91](end_span)
                    artifact = next(
                        (a for a in artifacts if a.get("name") == expected_artifact),
                        None,
                    )[span_92](start_span)[span_92](end_span)
                    if artifact is None:[span_93](start_span)[span_93](end_span)
                        raise RuntimeError("Workflow успешен, но артефакт не найден")[span_94](start_span)[span_94](end_span)
                    archive = self._request(
                        "GET", artifact["archive_download_url"], allow_redirects=True
                    ).content[span_95](start_span)[span_95](end_span)
                    destination_zip.write_bytes(archive)[span_96](start_span)[span_96](end_span)
                    return run_id[span_97](start_span)[span_97](end_span)

            time.sleep(POLL_INTERVAL_SECONDS)[span_98](start_span)[span_98](end_span)

        suffix = f" (run id {run_id})" if run_id else "[span_99](start_span)"[span_99](end_span)
        raise TimeoutError(f"Истекло время ожидания GitHub Actions{suffix}")[span_100](start_span)[span_100](end_span)


validate_config()[span_101](start_span)[span_101](end_span)
supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)[span_102](start_span)[span_102](end_span)
github = GitHubClient(GITHUB_TOKEN, GITHUB_REPOSITORY)[span_103](start_span)[span_103](end_span)
bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN, threaded=True, num_threads=8)[span_104](start_span)[span_104](end_span)
workflow_lock = threading.Lock()[span_105](start_span)[span_105](end_span)
workflow_ready = False[span_106](start_span)[span_106](end_span)


def ensure_workflow_once() -> None:[span_107](start_span)[span_107](end_span)
    global workflow_ready[span_108](start_span)[span_108](end_span)
    if workflow_ready:[span_109](start_span)[span_109](end_span)
        return[span_110](start_span)[span_110](end_span)
    with workflow_lock:[span_111](start_span)[span_111](end_span)
        if not workflow_ready:[span_112](start_span)[span_112](end_span)
            github.ensure_workflow()[span_113](start_span)[span_113](end_span)
            workflow_ready = True[span_114](start_span)[span_114](end_span)


def normalize_username(value: str) -> str:[span_115](start_span)[span_115](end_span)
    return value.strip().lstrip("@").lower()[span_116](start_span)[span_116](end_span)


def has_access(username: str | None) -> bool:[span_117](start_span)[span_117](end_span)
    if not username:[span_118](start_span)[span_118](end_span)
        return False[span_119](start_span)[span_119](end_span)
    normalized = normalize_username(username)[span_120](start_span)[span_120](end_span)
    result = (
        supabase.table("allowed_users")
        .select("id,username,active")
        .eq("username", normalized)
        .eq("active", True)
        .limit(1)
        .execute()
    )[span_121](start_span)[span_121](end_span)
    return bool(result.data)[span_122](start_span)[span_122](end_span)


def allow_username(username: str) -> None:
    """Обновляет существующую запись либо создаёт новую."""
    normalized = normalize_username(username)[span_123](start_span)[span_123](end_span)
    existing = (
        supabase.table("allowed_users")
        .select("id")
        .eq("username", normalized)
        .limit(1)
        .execute()
    )[span_124](start_span)[span_124](end_span)
    if existing.data:[span_125](start_span)[span_125](end_span)
        supabase.table("allowed_users").update({"active": True}).eq(
            "id", existing.data[0]["id"]
        ).execute()[span_126](start_span)[span_126](end_span)
    else:[span_127](start_span)[span_127](end_span)
        supabase.table("allowed_users").insert(
            {"username": normalized, "active": True}
        ).execute()[span_128](start_span)[span_128](end_span)


@bot.message_handler(commands=["start", "help"])
def start_handler(message: telebot.types.Message) -> None:[span_129](start_span)[span_129](end_span)
    bot.reply_to(
        message,
        "Отправьте мне мод в формате .jar. После проверки доступа файл будет "
        "защищён в приватном GitHub Actions и возвращён в этот чат.",
    )[span_130](start_span)[span_130](end_span)


@bot.message_handler(commands=["allow"])
def allow_handler(message: telebot.types.Message) -> None:[span_131](start_span)[span_131](end_span)
    if message.from_user is None or message.from_user.id != MY_TELEGRAM_ID:[span_132](start_span)[span_132](end_span)
        bot.reply_to(message, "❌ Эта команда доступна только владельцу бота.")[span_133](start_span)[span_133](end_span)
        return[span_134](start_span)[span_134](end_span)

    parts = (message.text or "").split(maxsplit=1)[span_135](start_span)[span_135](end_span)
    if len(parts) != 2 or not re.fullmatch(r"@?[A-Za-z0-9_]{5,32}", parts[1].strip()):[span_136](start_span)[span_136](end_span)
        bot.reply_to(message, "Использование: /allow @username")[span_137](start_span)[span_137](end_span)
        return[span_138](start_span)[span_138](end_span)

    username = normalize_username(parts[1])[span_139](start_span)[span_139](end_span)
    try:
        allow_username(username)[span_140](start_span)[span_140](end_span)
        bot.reply_to(message, f"✅ Доступ для @{username} включён.")[span_141](start_span)[span_141](end_span)
    except Exception:[span_142](start_span)[span_142](end_span)
        log.exception("Ошибка Supabase в /allow")[span_143](start_span)[span_143](end_span)
        bot.reply_to(message, "❌ Не удалось обновить доступ в Supabase.")[span_144](start_span)[span_144](end_span)


def safe_output_name(original_name: str) -> str:[span_145](start_span)[span_145](end_span)
    stem = Path(original_name).stem[span_146](start_span)[span_146](end_span)
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "mod[span_147](start_span)"[span_147](end_span)
    return f"{stem}-protected.jar[span_148](start_span)"[span_148](end_span)


def extract_result_jar(archive_path: Path, output_dir: Path) -> Path:
    """Безопасно извлекает первый JAR из ZIP-артефакта."""
    with zipfile.ZipFile(archive_path) as archive:[span_149](start_span)[span_149](end_span)
        jar_members = [
            i for i in archive.infolist()
            if not i.is_dir() and i.filename.lower().endswith(".jar")
        ][span_150](start_span)[span_150](end_span)
        if not jar_members:[span_151](start_span)[span_151](end_span)
            raise RuntimeError("В артефакте GitHub нет .jar файла")[span_152](start_span)[span_152](end_span)
        member = jar_members[0][span_153](start_span)[span_153](end_span)
        target = output_dir / Path(member.filename).name[span_154](start_span)[span_154](end_span)
        with archive.open(member) as source, target.open("wb") as destination:[span_155](start_span)[span_155](end_span)
            shutil.copyfileobj(source, destination)[span_156](start_span)[span_156](end_span)
        return target[span_157](start_span)[span_157](end_span)


@bot.message_handler(content_types=["document"])
def document_handler(message: telebot.types.Message) -> None:[span_158](start_span)[span_158](end_span)
    document = message.document[span_159](start_span)[span_159](end_span)
    if document is None:[span_160](start_span)[span_160](end_span)
        return[span_161](start_span)[span_161](end_span)

    filename = document.file_name or "file.jar[span_162](start_span)"[span_162](end_span)
    if not filename.lower().endswith(".jar"):[span_163](start_span)[span_163](end_span)
        bot.reply_to(message, "❌ Принимаются только файлы с расширением .jar.")[span_164](start_span)[span_164](end_span)
        return[span_165](start_span)[span_165](end_span)

    try:[span_166](start_span)[span_166](end_span)
        if not has_access(message.from_user.username if message.from_user else None):[span_167](start_span)[span_167](end_span)
            bot.reply_to(message, "❌ У вас нет доступа к обфускатору VerAntiLeak")[span_168](start_span)[span_168](end_span)
            return[span_169](start_span)[span_169](end_span)
    except Exception:[span_170](start_span)[span_170](end_span)
        log.exception("Ошибка проверки доступа Supabase")[span_171](start_span)[span_171](end_span)
        bot.reply_to(message, "❌ Не удалось проверить доступ. Попробуйте позже.")[span_172](start_span)[span_172](end_span)
        return[span_173](start_span)[span_173](end_span)

    if document.file_size and document.file_size > MAX_JAR_SIZE:[span_174](start_span)[span_174](end_span)
        bot.reply_to(
            message,
            "❌ Файл больше 20 МБ и не может быть скачан через стандартный Telegram Bot API.",
        )[span_175](start_span)[span_175](end_span)
        return[span_176](start_span)[span_176](end_span)

    status = bot.reply_to(message, "⏳ Файл принят. Запускаю защиту в GitHub Actions…")[span_177](start_span)[span_177](end_span)
    job_id = uuid.uuid4().hex[span_178](start_span)[span_178](end_span)
    repo_path: str | None = None[span_179](start_span)[span_179](end_span)
    repo_sha: str | None = None[span_180](start_span)[span_180](end_span)
    run_completed = False[span_181](start_span)[span_181](end_span)

    try:[span_182](start_span)[span_182](end_span)
        ensure_workflow_once()[span_183](start_span)[span_183](end_span)
        with tempfile.TemporaryDirectory(prefix="verantileak_") as tmp:[span_184](start_span)[span_184](end_span)
            temp_dir = Path(tmp)[span_185](start_span)[span_185](end_span)
            input_path = temp_dir / "input.jar[span_186](start_span)"[span_186](end_span)
            archive_path = temp_dir / "artifact.zip[span_187](start_span)"[span_187](end_span)

            file_info = bot.get_file(document.file_id)[span_188](start_span)[span_188](end_span)
            downloaded = bot.download_file(file_info.file_path)[span_189](start_span)[span_189](end_span)
            input_path.write_bytes(downloaded)[span_190](start_span)[span_190](end_span)
            if not input_path.is_file() or input_path.stat().st_size == 0:[span_191](start_span)[span_191](end_span)
                raise RuntimeError("Telegram вернул пустой файл")[span_192](start_span)[span_192](end_span)

            output_name = safe_output_name(filename)[span_193](start_span)[span_193](end_span)
            repo_path, repo_sha = github.upload_input(input_path, job_id)[span_194](start_span)[span_194](end_span)
            github.dispatch(job_id, repo_path, output_name)[span_195](start_span)[span_195](end_span)

            bot.edit_message_text(
                "⏳ GitHub Actions выполняет обфускацию. Обычно это занимает 1–3 минуты…",
                chat_id=status.chat.id,
                message_id=status.message_id,
            )[span_196](start_span)[span_196](end_span)

            github.wait_for_artifact(job_id, archive_path)[span_197](start_span)[span_197](end_span)
            run_completed = True[span_198](start_span)[span_198](end_span)
            result_jar = extract_result_jar(archive_path, temp_dir)[span_199](start_span)[span_199](end_span)

            with result_jar.open("rb") as jar_file:[span_200](start_span)[span_200](end_span)
                bot.send_document(
                    message.chat.id,
                    jar_file,
                    visible_file_name=output_name,
                    caption="✅ Ваш мод успешно защищен с помощью VerAntiLeak!",
                    reply_to_message_id=message.message_id,
                )[span_201](start_span)[span_201](end_span)

            try:[span_202](start_span)[span_202](end_span)
                bot.delete_message(status.chat.id, status.message_id)[span_203](start_span)[span_203](end_span)
            except Exception:[span_204](start_span)[span_204](end_span)
                pass[span_205](start_span)[span_205](end_span)

    except TimeoutError:[span_206](start_span)[span_206](end_span)
        log.exception("Таймаут job %s", job_id)[span_207](start_span)[span_207](end_span)
        bot.reply_to(
            message,
            "❌ GitHub Actions не успел завершиться за отведённое время. "
            f"Код задания: {job_id}",
        )[span_208](start_span)[span_208](end_span)
    except Exception as exc:[span_209](start_span)[span_209](end_span)
        log.exception("Ошибка обработки job %s", job_id)[span_210](start_span)[span_210](end_span)
        bot.reply_to(
            message,
            "❌ Не удалось обработать файл. Проверьте журнал запуска и GitHub Actions. "
            f"Код задания: {job_id}. Ошибка: {str(exc)[:300]}",
        )[span_211](start_span)[span_211](end_span)
    finally:[span_212](start_span)[span_212](end_span)
        # Удаляем исходный JAR только после завершения run, чтобы workflow точно
        # успел сделать checkout. При таймауте файл намеренно остаётся в приватном
        # репозитории, иначе всё ещё выполняющийся workflow мог бы его потерять.
        if run_completed and repo_path and repo_sha:[span_213](start_span)[span_213](end_span)
            try:[span_214](start_span)[span_214](end_span)
                github.delete_input(repo_path, repo_sha, job_id)[span_215](start_span)[span_215](end_span)
            except Exception:[span_216](start_span)[span_216](end_span)
                log.exception("Не удалось удалить входной JAR job %s", job_id)[span_217](start_span)[span_217](end_span)


@bot.message_handler(func=lambda _message: True)
def fallback_handler(message: telebot.types.Message) -> None:[span_218](start_span)[span_218](end_span)
    bot.reply_to(message, "Отправьте .jar файл или используйте /help.")[span_219](start_span)[span_219](end_span)


def main() -> None:[span_220](start_span)[span_220](end_span)
    # Проверяем/создаём workflow при старте, чтобы ошибка токена была видна сразу.
    ensure_workflow_once()[span_221](start_span)[span_221](end_span)
    log.info("VerAntiLeak bot запущен")[span_222](start_span)[span_222](end_span)
    
    # Запуск фонового веб-сервера для круглосуточного удержания онлайна (keep-alive)
    Thread(target=run_web).start()
    
    bot.infinity_polling(
        timeout=30,
        long_polling_timeout=30,
        skip_pending=True,
        allowed_updates=["message"],
    )[span_223](start_span)[span_223](end_span)


if __name__ == "__main__":
    main()[span_224](start_span)[span_224](end_span)