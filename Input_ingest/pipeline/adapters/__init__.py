"""adapter 注册表：自动发现本目录下所有 SiteAdapter 子类。"""
from __future__ import annotations

import importlib
import pkgutil
import sys

from .base import SiteAdapter

_registry: list[SiteAdapter] | None = None
#: 发现阶段的问题（坏 adapter 文件等），供上层记入报告
discovery_warnings: list[str] = []


def _discover() -> list[SiteAdapter]:
    adapters: list[SiteAdapter] = []
    discovery_warnings.clear()
    for mod_info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if mod_info.name in ("base", "__init__"):
            continue
        # 单个坏 adapter 不能拖垮整个注册表（否则违背「加一个文件即扩展」的设计）
        try:
            module = importlib.import_module(f"{__name__}.{mod_info.name}")
        except Exception as e:
            discovery_warnings.append(f"adapter '{mod_info.name}' 加载失败已跳过: {e}")
            print(f"⚠ adapter '{mod_info.name}' 加载失败已跳过: {e}", file=sys.stderr)
            continue
        for obj in vars(module).values():
            if (isinstance(obj, type) and issubclass(obj, SiteAdapter)
                    and obj is not SiteAdapter):
                try:
                    adapters.append(obj())
                except Exception as e:
                    discovery_warnings.append(
                        f"adapter '{mod_info.name}.{obj.__name__}' 实例化失败已跳过: {e}")
    # 稳定排序：先 priority，再类名，tie-break 确定
    return sorted(adapters, key=lambda a: (a.priority, a.name))


def find_adapter(url: str) -> SiteAdapter | None:
    """返回第一个 matches(url) 的 adapter（按 priority 排序），无则 None。

    matches() 抛异常的 adapter 会被跳过，不影响其他 adapter。
    """
    global _registry
    if _registry is None:
        _registry = _discover()
    for adapter in _registry:
        try:
            if adapter.matches(url):
                return adapter
        except Exception as e:
            discovery_warnings.append(f"adapter '{adapter.name}'.matches 抛异常已跳过: {e}")
    return None
