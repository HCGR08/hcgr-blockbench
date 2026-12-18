# HCGR 方铸 · Blockbench

一个中文 Codex Skill，把 **纯 Cube 造型**和 **Minecraft 物品原生绘画**放在同一套工作流程里。可以从参考图搭灰模，也可以限定「只修接缝」或「只改纹理」，把改动前后的差异留给你检查。

![四段弧形护板的正截面和斜投影，橙色标记三条待验的共边](examples/guard.svg)

上图是仓库里 [4 块护板](examples/guard.bbmodel) 的几何示意，橙色对应[接缝清单](examples/joints.json)中的三条外沿。外沿接得上，内角仍可能搭接。这也是为什么要分别检查端点和实际画面。

## 先试一下

安装 Git 和 Python 3.10+ 后，在项目根目录执行。目标目录应为空或不存在；已有同名技能时先核对版本。

```sh
git clone https://github.com/HCGR08/hcgr-blockbench.git .agents/skills/hcgr-blockbench
cd .agents/skills/hcgr-blockbench
python scripts/review.py examples/guard.bbmodel --max-cubes 4 --joints examples/joints.json
```

预期：`ok: true`，4 个 Cube，0 个 Mesh，3 个接头的 `max_error` 小于 `1e-6`。离线工具只用 Python 标准库，不需要登录、运行游戏或打开 Blockbench。若只下载 ZIP，把含 `SKILL.md` 的目录命名为 `hcgr-blockbench` 放进项目的 `.agents/skills/`，再开一个会话。

在 Codex 里输入 `$hcgr-blockbench`，例如：

> 用 $hcgr-blockbench 参照侧视图做一个分段的弧形护手。外沿连续，内侧留出握柄空间，限定 7 块，交付可编辑草模和接头误差。

> 用 $hcgr-blockbench 给这副拳铠全展开并重绘到一张 128×128 图集。左右手独立，保留原件，不能改方块、组树、轴心或手持角度。

## 能做什么

| 工作 | 技能给出的做法 | 可复查的结果 |
|---|---|---|
| [造型与局部修复](references/shape.md) | 拆截面、搭护板、定开口、按运动部件分组 | 指定边的两端坐标、含隐藏件的块数、同镜头对照 |
| [物品绘制与导出](references/item.md) | 保护未保存编辑、整件分光、独立展 UV、原生笔触、描边与动效选型 | 笔画与撤销历史、实际 PNG 尺寸、显示槽位及导出依赖 |
| [离线检查](references/checks.md) | 按需设预算、对照基线、找 UV 叠放、检查接缝 | 机器可读的 JSON，区分不达标与无法检查 |

这里的 **Skill 是工作指令和离线工具，不是编辑器插件**。要实际绘制物品，需要当前 Blockbench MCP 提供可撤销的 Paint 工具。连接不可用时会指出阻塞，不生成位图替代笔画。离线检查不能证明绘画来源、游戏兼容性或性能。

## 命令示例

在技能根目录生成一个新草模，输出目录必须不存在：

```sh
python scripts/arc.py guard-demo --radius 15 --sweep 120 --parts 7
python scripts/review.py guard-demo/guard.bbmodel --joints guard-demo/joints.json --max-cubes 7
```

重绘前后对照，替换为自己的文件：

```sh
python scripts/review.py after.bbmodel --baseline before.bbmodel --unique-uv --png item.png --atlas 128x128
```

`--unique-uv` 用于逐面独占的项目，`--atlas` 用于单张静态图集。未指定的检查不会自动执行。运行测试：`python -m unittest discover -s tests -v`。

## 许可与协作

本仓库的原创指令、脚本、测试和护板示例按 [MIT](LICENSE) 开源。可单独使用；也可与本机合法安装的 `blockbench-cube-modeling`、`minecraft-modeling-item` [分工协作](references/companions.md)。仓库不分发这两个项目的代码、文档、示例或插件，不改变其原有许可。项目与 Blockbench、Minecraft 官方无隶属关系。
