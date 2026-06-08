# Codeyizhan Image Skill

这是一个 Codex skill，用于通过当前 Codex 配置中的 OpenAI-compatible provider 进行图像生成和图像编辑。它优先使用 `/responses` 流式图像生成/编辑，以便长任务能持续看到进度事件；同时保留 `/images` 生成、编辑和批量生成路径。

## 能力范围

- 文生图：`responses-generate`
- 参考图/编辑图：`responses-edit`
- 多版本编辑：`responses-edit-batch`
- 失败变体重跑：`rerun-failed`
- 批次机械评分：`review-batch`
- 复杂输入预处理：`prepare-edit-inputs`
- 传统 Image API：`generate`、`edit`、`generate-batch`
- 环境诊断：`doctor`、`models`

## 默认参数

默认配置保存在 `config.json`，不保存 API key。

推荐默认值：

- `quality=medium`：当前稳定性和细节的平衡点。
- `size=1024x1024`：首轮草稿和参考编辑更稳定。
- `responses_model=gpt-5.5`：用于 `/responses` 图像生成/编辑。
- `image_model=gpt-image-2`：用于 `/images` 生成/编辑。
- `retries=1`：默认只执行一次，失败后交给用户判断是否继续。
- `max_wait=600`：单次同步调用最长等待 10 分钟。
- `heartbeat=60`：同步长调用每 60 秒输出一次仍在等待的状态。

查看配置：

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --show
```

保存推荐配置：

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py configure --defaults
```

## API 注意事项

- 优先使用 `/responses` 路径：`responses-generate` 和 `responses-edit` 能看到 `image_generation_call.in_progress`、`generating`、`keepalive` 等事件。
- 如果请求在出现上述事件前就报 DNS/connect 错误，优先按网络或沙盒权限问题处理。
- 某些 provider 可能禁止 `models` 列表接口，`403` 不一定代表生图不可用。
- `partial_images` 默认关闭；除非需要预览中间图，否则优先等待最终图。
- `input_fidelity high` 和 `reasoning_effort high` 属于实验参数，不建议默认使用。
- 复杂多图编辑先用 `quality=medium` 和 1024px 参考图跑通，再考虑 `quality=high` 或宽屏输出。
- 多版本复杂编辑建议从 `--count 4 --concurrency 2 --quality medium` 开始。

## 提示词原则

复杂图像编辑不要只写“增强”“优化”“更明显”。建议固定拆成：

```text
画面用途：
参考图角色：
必须保持：
只修改：
构图/空间关系：
材质/光效：
文字要求：
禁止项：
输出规格：
```

关键原则：

- 每张参考图必须说明角色，避免模型把风格、构图和对象逻辑混在一起。
- “必须保持”和“只修改”分开写，避免要求互相冲突。
- 对容易丢失的元素，写清它的位置、连续性、依附关系和禁止变化。
- 对网格、覆盖层、边界线、热区、视域等技术可视化元素，写清它是共享表面、区域分区，还是独立对象。
- 对文字要求要明确：是否允许文字、数字、标签、箭头、HUD、水印或乱码。

更完整的通用提示词规范见 `references/prompting.md`。

## 常用命令

文生图：

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-generate \
  --prompt-file prompt.md \
  --size 1024x1024 \
  --quality medium
```

编辑图片：

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-edit \
  --image input.png \
  --prompt-file prompt.md \
  --size 1024x1024 \
  --quality medium
```

多版本编辑：

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py responses-edit-batch \
  --image input.png \
  --prompt-file prompt.md \
  --count 4 \
  --concurrency 2 \
  --quality medium
```

准备复杂参考图：

```bash
python3 skills/codeyizhan-image/scripts/codeyizhan_image.py prepare-edit-inputs \
  --image input.png \
  --max-dim 1024 \
  --format jpg \
  --jpeg-quality 82
```

## 安全约束

- 不要把 API key 写进项目文件。
- 不要提交 `.env`、运行日志、生成输出、虚拟环境或缓存文件。
- 运行日志只记录非密钥元数据。
- `.gitignore` 已默认排除常见输出和本地环境目录。
