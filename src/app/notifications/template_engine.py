"""
Движок шаблонов для уведомлений.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from src.config import get_logger

logger = get_logger(__name__)

# Путь к директории с шаблонами
TEMPLATES_DIR = Path(__file__).parent / "templates"


class TemplateEngine:
    """
    Движок шаблонов для уведомлений.
    
    Поддерживает простой синтаксис шаблонов:
    - {{ variable }} - подстановка переменной
    - {% for item in list %} ... {% endfor %} - цикл
    - {% if condition %} ... {% endif %} - условие (базовая поддержка)
    """

    def __init__(self, templates_dir: Path = TEMPLATES_DIR) -> None:
        """
        Инициализировать движок шаблонов.
        
        Args:
            templates_dir: путь к директории с шаблонами
        """
        self.templates_dir = templates_dir
        self._cache: dict[str, str] = {}

    @lru_cache(maxsize=128)
    def _load_template(self, template_path: Path) -> str:
        """
        Загрузить шаблон из файла.
        
        Args:
            template_path: путь к файлу шаблона
            
        Returns:
            Содержимое шаблона
        """
        try:
            return template_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            logger.error(f"Template not found: {template_path}")
            raise
        except Exception as e:
            logger.error(f"Error loading template {template_path}: {e}")
            raise

    def render(self, template_name: str, variables: dict[str, Any]) -> str:
        """
        Отрендерить шаблон с переменными.
        
        Args:
            template_name: имя шаблона (например, "signals/new_signal.md")
            variables: словарь с переменными для подстановки
            
        Returns:
            Отрендеренный текст
        """
        template_path = self.templates_dir / template_name
        template_content = self._load_template(template_path)
        
        # Сначала обрабатываем циклы
        content = self._process_loops(template_content, variables)
        
        # Затем обрабатываем условия
        content = self._process_conditions(content, variables)
        
        # Затем подставляем переменные
        content = self._substitute_variables(content, variables)
        
        return content.strip()

    def _process_loops(self, content: str, variables: dict[str, Any]) -> str:
        """
        Обработать циклы {% for ... in ... %}.
        
        Args:
            content: содержимое шаблона
            variables: переменные
            
        Returns:
            Обработанное содержимое
        """
        # Паттерн для циклов
        loop_pattern = re.compile(
            r"{%\s*for\s+(\w+)\s+in\s+(\w+)\s*%}(.*?){%\s*endfor\s*%}",
            re.DOTALL,
        )
        
        def replace_loop(match: re.Match[str]) -> str:
            item_var = match.group(1)
            list_var = match.group(2)
            loop_body = match.group(3)
            
            if list_var not in variables:
                logger.warning(f"Variable {list_var} not found in template variables")
                return ""
            
            items = variables[list_var]
            if not isinstance(items, (list, tuple)):
                logger.warning(f"Variable {list_var} is not iterable")
                return ""
            
            result = []
            for item in items:
                # Создаём локальный контекст для итерации
                loop_vars = {**variables, item_var: item}
                # Рекурсивно обрабатываем тело цикла
                loop_result = self._substitute_variables(loop_body, loop_vars)
                result.append(loop_result)
            
            return "\n".join(result)
        
        return loop_pattern.sub(replace_loop, content)

    def _process_conditions(self, content: str, variables: dict[str, Any]) -> str:
        """
        Обработать условия {% if ... %}.
        
        Args:
            content: содержимое шаблона
            variables: переменные
            
        Returns:
            Обработанное содержимое
        """
        # Паттерн для условий
        if_pattern = re.compile(
            r"{%\s*if\s+(\w+)\s*%}(.*?){%\s*endif\s*%}",
            re.DOTALL,
        )
        
        def replace_condition(match: re.Match[str]) -> str:
            var_name = match.group(1)
            condition_body = match.group(2)
            
            # Проверяем условие (переменная существует и истинна)
            condition_value = variables.get(var_name)
            if condition_value:
                return condition_body
            return ""
        
        return if_pattern.sub(replace_condition, content)

    def _substitute_variables(self, content: str, variables: dict[str, Any]) -> str:
        """
        Подставить переменные в шаблон.
        
        Args:
            content: содержимое шаблона
            variables: переменные
            
        Returns:
            Текст с подставленными переменными
        """
        # Паттерн для переменных {{ variable }}
        var_pattern = re.compile(r"{{\s*(\w+(?:\.\w+)*)\s*}}")
        
        def replace_var(match: re.Match[str]) -> str:
            var_path = match.group(1)
            
            # Поддержка вложенных атрибутов (variable.attribute)
            parts = var_path.split(".")
            value = variables
            try:
                for part in parts:
                    if isinstance(value, dict):
                        value = value[part]
                    else:
                        value = getattr(value, part)
                
                # Форматируем значение
                if value is None:
                    return ""
                return str(value)
            except (KeyError, AttributeError, TypeError):
                logger.warning(f"Variable {var_path} not found in template variables")
                return f"{{{{ {var_path} }}}}"
        
        return var_pattern.sub(replace_var, content)




