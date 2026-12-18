# 检查台

从技能根目录运行。需要 Python 3.10+，只用标准库。如有指定的本机虚拟环境，用该解释器替代 `python`。项目输入必须是未压缩的 UTF-8 JSON `.bbmodel`。`review.py` 不改工程，不连接编辑器，不按工程里的路径打开外部文件。报告写到标准输出，可由调用方保存到新位置。

## 盘点和预算

```sh
python scripts/review.py examples/guard.bbmodel --max-cubes 4
```

无附加选项时**只有** `inventory`：工程元素是否非空、能否盘点成纯 Cube。`cubes` 计入隐藏和不导出件，`directly_hidden_cubes` 仅统计自身关闭可见性的块，不推断父组隐藏。Mesh 或其他元素（包括辅助点）都会使严格纯块判定失败，即使本轮用户允许也要说明例外。不是完整格式验证，也不会自动删件。

## 验证指定的外沿

```sh
python scripts/review.py examples/guard.bbmodel --joints examples/joints.json --tolerance 0.000001
```

`--joints` 接受非空数组。每条记录为两个不同方块的边，名字唯一。例如：

```json
[{"name":"outer-1", "a":["left-uuid","100","101"], "b":["right-uuid","000","001"]}]
```

用实际 UUID 替换占位标识。三位角点码从左到右对应 X、Y、Z；`0` 取 `from`、`1` 取 `to`。一条边只改变一位。默认误差上限 `1e-6` 个模型单位。对比同向和反向的两种配对，取较好配对中较大的端点距离作为 `error`，`a`、`b` 仍按输入顺序报告坐标。严禁为了让结果通过而事后放宽容差。

仅适用于 `free`、`java_block` 的静态、正尺寸 Cube，缺少模型格式标识时假定为 `free`。使用模型空间轴心与 ZYX 欧拉角，即对点先转 X，再 Y，再 Z，先自身后逐层父组。识别嵌套 outliner 及 5.x 的 groups 引用。不同旋转约定、动画项目、非空独立组内嵌子节点、缩放、倒置壳、膨胀或未识别的扩展字段可能无法检查。不要删掉变换后声称原工程通过。结果不含 Display、整体体积、穿插、法线、透明度或目标轮廓匹配。

## 生成新的练习件

```sh
python scripts/arc.py work/guard-a --radius 12 --sweep 90 --parts 4 --thickness 1 --width 3
python scripts/review.py work/guard-a/guard.bbmodel --joints work/guard-a/joints.json
```

父目录 `work` 需已存在，末级 `guard-a` 必须不存在。上面列出的均为默认参数。角度用度，范围 `(0, 360)`，段数 2 至 256。半径、厚度、宽度范围为 0.001 至 256，弦长至少 0.001，厚度小于弦心距。输出是不带纹理的 Free 格式草模和一份外侧接头表。内侧直角会搭接，不是实体布尔结果或 Java 物品。相同输入会重复使用相同标识。

草模的 16×16 仅为占位 UV，所有面尚未绑定。先按目标尺寸建空白纹理并完成映射，再验收独立 UV。未绑定时即使 `overlaps` 为零，`faces` 也为零，`uv.ok` 为假。

## 只改贴图时

```sh
python scripts/review.py candidate.bbmodel --baseline before.bbmodel --unique-uv --atlas 128x128 --png item.png
```

各项可分开用，`--atlas` 与 `--png` 必须成对。示例中的尺寸只是参数。

- `--baseline` 对照保存的元素顺序、标识、名称、主要几何与变换、可见性和导出标记、组树、Display、动画、模型格式与父模型。忽略选择、展开、纹理与逐面数据，允许 UV 改动。它不验证面启用状态、着色、文件依赖、插件专有属性或视觉等价。格式迁移造成的默认字段差异也可能被报告。
- `--unique-uv` 检查逐面矩形，按纹理索引或 UUID 分开计算。同一纹理共边不算重叠，反向坐标归一后有交叠面积就算。`faces` 是界内的有效面数，`overlaps` 是相交面**对**数。包含隐藏件；`texture: null` 表示停用，`false` 表示未绑定。Box UV 或无有效面的工程不通过。不检查像素内容、采样留白或半像素边界。不要求独立展开的项目无需开启。
- `--atlas` 用于单张静态图集，要求指定尺寸、项目 UV、纹理 UV、已声明的像素尺寸和指定 PNG 的 IHDR 宽高一致。缺少纹理 UV 字段时按项目尺寸。只核对 PNG 签名、头校验和与尺寸，不解码图片，也不证明所选文件和内嵌纹理一致。多图集、动画图条、像素尺寸与 UV 有意不等的任务要另行核查。

## 解读结果

`0` 表示本次所选静态检查通过；`1` 表示有未达标项；`2` 表示参数、输入、读取或支持范围问题，先读标准错误。没出现在 `checks` 里的项目没有检查。任何退出码都不能替代原生绘画记录、离屏视图、导出包解析或客户端测试。
