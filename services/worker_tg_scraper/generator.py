"""
Archive Generator.
Generates HTML report and ZIP archive from dumped messages.
"""

import json
import shutil
import zipfile
from pathlib import Path
from typing import List, Dict, Any

from jinja2 import Template

from common import get_logger

logger = get_logger(__name__)


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Архив канала {{ channel }}</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background-color: #f5f5f5; margin: 0; padding: 20px; }
        .container { max-width: 800px; margin: 0 auto; background: white; padding: 20px; border-radius: 12px; box-shadow: 0 2px 5px rgba(0,0,0,0.1); }
        .header { text-align: center; border-bottom: 1px solid #eee; padding-bottom: 20px; margin-bottom: 20px; }
        .stats { color: #666; font-size: 0.9em; }
        .message { border-bottom: 1px solid #f0f0f0; padding: 15px 0; display: flex; flex-direction: column; }
        .message:last-child { border-bottom: none; }
        .meta { display: flex; justify-content: space-between; color: #888; font-size: 0.85em; margin-bottom: 8px; }
        .content { font-size: 16px; line-height: 1.5; white-space: pre-wrap; color: #1a1a1a; }
        .media-tag { display: inline-block; background: #e3f2fd; color: #1976d2; padding: 2px 6px; border-radius: 4px; font-size: 0.8em; margin-bottom: 5px; }
        .views { display: flex; align-items: center; gap: 4px; }
        a { color: #0088cc; text-decoration: none; }
        a:hover { text-decoration: underline; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>📄 Архив @{{ channel }}</h1>
            <div class="stats">
                Всего сообщений: {{ messages|length }}<br>
                Дата создания: {{ date }}
            </div>
        </div>

        {% for msg in messages %}
        <div class="message" id="msg{{ msg.id }}">
            <div class="meta">
                <a href="{{ msg.link }}" target="_blank">#{{ msg.id }}</a>
                <span>{{ msg.date[:10] }} {{ msg.date[11:16] }}</span>
            </div>
            
            {% if msg.has_media %}
            <div class="media-tag">📎 {{ msg.media_type }}</div>
            {% endif %}

            <div class="content">{{ msg.text }}</div>
            
            <div class="meta" style="margin-top: 8px;">
                <span></span>
                <span class="views">👁 {{ msg.views or 0 }}</span>
            </div>
        </div>
        {% endfor %}
    </div>
</body>
</html>
"""


class ArchiveGenerator:
    def __init__(self, task_id: str, working_dir: Path):
        self.task_id = task_id
        self.working_dir = working_dir
        self.archive_name = f"archive_{task_id}.zip"
        self.html_name = "archive.html"
        self.json_name = "dump.json"

    def generate(self, channel_name: str, messages: List[Dict[str, Any]]) -> Path:
        """
        Generate HTML and ZIP archive.
        Returns path to the final ZIP file.
        """
        try:
            # 1. Render HTML
            from datetime import datetime
            template = Template(HTML_TEMPLATE)
            html_content = template.render(
                channel=channel_name,
                messages=messages,
                date=datetime.now().strftime("%Y-%m-%d %H:%M")
            )
            
            html_path = self.working_dir / self.html_name
            with open(html_path, 'w', encoding='utf-8') as f:
                f.write(html_content)
                
            # 2. Create ZIP
            zip_path = self.working_dir / self.archive_name
            
            with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # Add HTML
                zipf.write(html_path, arcname=f"{channel_name}_history.html")
                
                # Add JSON dump if exists
                json_path = self.working_dir / self.json_name
                if json_path.exists():
                    zipf.write(json_path, arcname="raw_data.json")
            
            logger.info("archive_generated", path=str(zip_path), size=zip_path.stat().st_size)
            return zip_path

        except Exception as e:
            logger.error("archive_generation_failed", error=str(e))
            raise e
