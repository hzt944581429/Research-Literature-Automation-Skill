# 通用科研文献自动化 Skill
将 `research-literature-automation` 目录按照所用 Agent 的 Skill 安装说明安装，然后要求 Agent 配置科研文献自动化。Agent 必须分阶段询问并确认研究方向、检索式、数据库、筛选条件、时间范围、数量、Zotero目录、PDF、费用和运行时间。公开源码与个人私有运行仓库分离。日常运行不调用大模型。

已实现 Europe PMC、Crossref、OpenAlex 三个检索适配器；可选 easyScholar JCR 分区、期刊白名单或不限制期刊。支持主时间窗口与备选窗口、查重、已有个人 Zotero 分类、每日标签计数和开放获取 PMC PDF 尝试上传。模板没有定时设置。其他数据库、群组库、严格语言/排除词过滤及跨库统一文献类型判断尚未实现；Agent 不得声称已支持。关键词检索不等于科学相关性评价。API 免费额度及 Zotero 存储费用须由使用者确认。

在 Skill 目录运行 `python -m unittest discover -s tests` 进行离线测试。真实 API、GitHub Actions 和 PDF 上传需在使用者授权后验证。本版本为预览版。详细交互及部署规范见 SKILL.md。

## 详细操作手册

[查看完整中文操作手册](USER_GUIDE_CN.md)
