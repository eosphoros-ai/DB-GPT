from dbgpt.agent.resource.tool.pack import ToolPack
from dbgpt.component import BaseComponent, ComponentType, SystemApp


class ModulePlugin(BaseComponent):
    """Keep the legacy Agent resource type available without a plugin market."""

    name = ComponentType.PLUGIN_HUB

    def init_app(self, system_app: SystemApp) -> None:
        # PluginToolPack still reads this registry when listing Agent resources.
        self.tools = ToolPack([])


module_plugin = ModulePlugin()
