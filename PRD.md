# 飞书数据源插件 PRD（产品需求文档）

## 1. 项目概述

### 1.1 基本信息
- **项目名称**：feishu datasource plugin
- **版本**：0.0.1
- **作者**：ztxiao
- **插件类型**：datasource（数据源插件）
- **目标平台**：Dify AI 开发平台

### 1.2 产品定位
这是一个Dify数据源插件，用于在Dify知识库流水线中作为数据源连接飞书平台，将飞书知识库和云文档的内容无缝集成到Dify知识库中，为AI应用提供飞书生态的知识检索能力。

### 1.3 核心价值
- **生态整合**：打通飞书与Dify两大平台，实现企业知识的统一管理
- **自动化同步**：支持全量和增量同步，降低人工维护成本
- **格式兼容**：自动转换飞书文档为适合AI处理的格式
- **灵活配置**：支持多种数据类型和同步策略，满足不同场景需求

## 2. 产品功能矩阵

| 模块 | 功能 | 优先级 | 用户价值 |
|------|------|--------|----------|
| 🔑 授权模块 | 用户在Dify插件配置页中填写Feishu App ID/Secret等凭证 | P0 | 建立安全连接 |
| 📚 数据源选择 | 选择要同步的数据类型（文档、wiki、表格等） | P0 | 精准控制数据范围 |
| ⏱ 同步策略 | 支持全量拉取与增量同步（通过更新时间过滤） | P0 | 高效数据更新 |
| 🧠 数据入库 | 拉取后转换为markdown或纯文本，写入Dify知识库 | P0 | AI友好格式 |
| ⚙️ 配置项 | 支持通过Dify界面配置周期、路径、过滤规则等 | P1 | 灵活定制需求 |

## 3. 核心功能需求

### 3.1 授权认证模块

#### 3.1.1 凭证配置
**功能描述**：用户在Dify插件配置界面填写飞书应用凭证

**必需凭证**：
- `app_id`：飞书应用ID
- `app_secret`：飞书应用密钥

**接口交互**：
```python
# 凭证验证接口
def _validate_credentials(self, credentials: dict) -> bool:
    """
    验证飞书应用凭证有效性
    """
    app_id = credentials.get("app_id")
    app_secret = credentials.get("app_secret")

    # 调用飞书API验证凭证
    return self._verify_feishu_credentials(app_id, app_secret)
```

**验证逻辑**：
1. 使用tenant_access_token获取应用访问权限
2. 验证应用是否有访问知识库的权限
3. 返回验证结果和错误信息

### 3.2 数据源管理模块

#### 3.2.1 支持的数据类型

基于飞书API，支持以下数据源类型：

| 数据类型 | 飞书资源类型 | API接口 | 优先级 |
|----------|-------------|---------|--------|
| 云文档 | 飞书docs、飞书docx、飞书pdf | Aily数据知识API | P0 |
| 知识库 | 飞书Wiki | Aily数据知识API | P0 |
| 表格 | 飞书电子表格、飞书多维表格 | Aily数据知识API | P1 |
| 文件夹 | 飞书个人文件夹、飞书共享文件夹 | Aily数据知识API | P2 |
| 其他 | pdf、word、pptx等 | Aily数据知识API | P2 |

#### 3.2.2 数据源选择界面

**配置参数**：
```yaml
# 工具配置示例
parameters:
  - name: data_types
    type: select
    required: true
    label:
      en_US: Data Types
      zh_Hans: 数据类型
    options:
      - label: "飞书文档"
        value: "feishu_docs"
      - label: "飞书Wiki"
        value: "feishu_wiki"
      - label: "飞书表格"
        value: "feishu_sheets"

  - name: sync_mode
    type: select
    required: true
    label:
      en_US: Sync Mode
      zh_Hans: 同步模式
    options:
      - label: "全量同步"
        value: "full_sync"
      - label: "增量同步"
        value: "incremental_sync"
```

### 3.3 同步策略模块

#### 3.3.1 同步模式

**全量同步**：
- 首次连接或需要重新同步时使用
- 拉取指定范围内的所有文档
- 支持分页处理，避免API超时

**增量同步**：
- 基于文档更新时间（`updated_time`）进行过滤
- 只同步有变化的文档，提高效率
- 支持时间范围设置

#### 3.3.2 同步逻辑实现

```python
# 主要同步逻辑
def sync_feishu_data(self, config: dict) -> Generator[ToolInvokeMessage, None, None]:
    """
    同步飞书数据到Dify知识库
    """
    # 1. 获取数据知识列表
    data_assets = self._get_data_assets(config)

    # 2. 根据同步模式过滤数据
    filtered_assets = self._filter_assets_by_sync_mode(data_assets, config)

    # 3. 转换文档格式
    converted_documents = []
    for asset in filtered_assets:
        # 获取文档内容
        content = self._get_document_content(asset)
        # 转换为markdown
        markdown_content = self._convert_to_markdown(content, asset)
        converted_documents.append(markdown_content)

    # 4. 写入Dify知识库
    for doc in converted_documents:
        yield self.create_text_message(doc)
        yield self.create_variable_message("document", doc)
```

### 3.4 数据处理模块

#### 3.4.1 格式转换

**支持的目标格式**：
- **Markdown**：优先格式，保留格式信息
- **纯文本**：兼容性格式，去除富文本格式

**转换规则**：
```python
def _convert_to_markdown(self, content: str, asset_info: dict) -> str:
    """
    将飞书文档内容转换为Markdown格式
    """
    # 添加元数据
    metadata = {
        "title": asset_info.get("label", {}).get("zh_cn", ""),
        "source": "feishu",
        "source_type": asset_info.get("data_source_type", ""),
        "updated_time": asset_info.get("updated_time", ""),
        "tags": [tag.get("name") for tag in asset_info.get("tags", [])]
    }

    # 构建markdown
    markdown = f"""# {metadata['title']}

**来源**: 飞书文档
**类型**: {metadata['source_type']}
**更新时间**: {metadata['updated_time']}
**标签**: {', '.join(metadata['tags'])}

---

{content}

---
*本文档由飞书数据源插件自动同步*
"""
    return markdown
```

#### 3.4.2 数据清洗

- 移除飞书特有的格式标记
- 保留重要的结构信息（标题、列表、表格）
- 添加元数据便于追溯和管理
### 3.4.3 图片处理

#### 功能描述
飞书文档中的图片需要被下载并保存到Dify的文件存储中，然后将文档中的图片占位符替换为Dify中的文件地址。

#### 处理流程
1. **图片识别**：
   - 解析飞书文档内容，识别所有的图片占位符
   - 提取图片的token和元数据

2. **图片下载**：
   - 调用飞书API获取图片的临时下载链接
   - 下载图片内容到本地临时目录
   - 验证图片完整性

3. **图片上传**：
   - 将下载的图片上传到Dify文件存储
   - 获取Dify返回的文件访问URL

4. **内容替换**：
   - 将文档中的飞书图片占位符替换为Dify文件URL
   - 保持图片的alt文本和其他属性

#### 代码实现
```python
async def process_images(self, content: str, document_id: str) -> str:
    """
    处理文档中的图片
    :param content: 文档内容（Markdown格式）
    :param document_id: 文档ID
    :return: 处理后的文档内容
    """
    # 1. 使用正则表达式匹配飞书图片占位符
    # 示例格式：![alt](image-token)
    import re
    pattern = r'!\[(.*?)\]\(image-([a-f0-9-]+)(?::\w+)?\)'
    
    async def replace_image(match):
        alt_text = match.group(1)
        image_token = match.group(2)
        
        try:
            # 2. 获取图片临时下载链接
            download_url = await self.feishu_client.get_image_download_url(image_token)
            
            # 3. 下载图片
            image_data = await self.feishu_client.download_file(download_url)
            
            # 4. 上传到Dify
            file_url = await self.dify_client.upload_file(
                file_data=image_data,
                file_name=f"{document_id}_{image_token}.png",
                content_type="image/png"
            )
            
            # 5. 返回替换后的Markdown图片标签
            return f"![{alt_text}]({file_url})"
            
        except Exception as e:
            logger.error(f"处理图片失败: {str(e)}", exc_info=True)
            # 返回原始图片标签，避免内容丢失
            return match.group(0)
    
    # 替换所有图片
    return await asyncio.to_thread(re.sub, pattern, replace_image, content)
```
### 3.5 配置管理模块

#### 3.5.1 高级配置选项

```yaml
# 高级配置参数
parameters:
  - name: filter_keywords
    type: string
    required: false
    label:
      en_US: Filter Keywords
      zh_Hans: 过滤关键词
    description:
      en_US: Only sync documents containing these keywords (comma separated)
      zh_Hans: 只同步包含这些关键词的文档（逗号分隔）

  - name: exclude_keywords
    type: string
    required: false
    label:
      en_US: Exclude Keywords
      zh_Hans: 排除关键词
    description:
      en_US: Exclude documents containing these keywords (comma separated)
      zh_Hans: 排除包含这些关键词的文档（逗号分隔）

  - name: max_documents
    type: number
    required: false
    default: 100
    label:
      en_US: Max Documents
      zh_Hans: 最大文档数
    description:
      en_US: Maximum number of documents to sync in one batch
      zh_Hans: 单次批量同步的最大文档数
```

## 4. 技术架构设计

### 4.1 插件架构

```
feishu-datasource-plugin/
├── provider/
│   ├── feishu.yaml          # 插件配置
│   └── feishu.py            # 凭证验证
├── tools/
│   ├── sync_documents.yaml  # 文档同步工具配置
│   ├── sync_documents.py    # 文档同步实现
│   ├── list_assets.yaml     # 列出数据资产工具配置
│   └── list_assets.py       # 列出数据资产实现
├── utils/
│   ├── feishu_client.py     # 飞书API客户端
│   ├── data_converter.py    # 数据格式转换
│   └── sync_manager.py      # 同步管理逻辑
├── working/
│   └── progress.md          # 开发进度记录
├── manifest.yaml            # 插件主配置
├── main.py                  # 入口文件
├── requirements.txt         # 依赖列表
└── README.md               # 说明文档
```

### 4.2 API集成方案

#### 4.2.1 飞书API调用流程

```mermaid
sequenceDiagram
    participant Plugin as Dify插件
    participant API as 飞书API
    participant KB as Dify知识库

    Plugin->>API: 获取tenant_access_token
    API-->>Plugin: 返回access_token
    Plugin->>API: 获取数据知识列表
    API-->>Plugin: 返回数据资产列表
    Plugin->>API: 获取具体文档内容
    API-->>Plugin: 返回文档内容
    Plugin->>Plugin: 格式转换为Markdown
    Plugin->>KB: 写入知识库
    KB-->>Plugin: 确认写入成功
```

#### 4.2.2 关键API接口

**获取数据知识列表**：
```
GET https://open.feishu.cn/open-apis/aily/v1/apps/{app_id}/data_assets
```

**获取单个数据知识**：
```
GET https://open.feishu.cn/open-apis/aily/v1/apps/{app_id}/data_assets/{data_asset_id}
```

**获取凭证**：
```
POST https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal
```

### 4.3 错误处理机制

#### 4.3.1 API调用错误
- **权限不足**：提示用户检查应用权限配置
- **频率限制**：实现自动重试机制
- **网络超时**：设置合理的超时时间和重试次数

#### 4.3.2 数据处理错误
- **格式转换失败**：记录错误日志，跳过问题文档
- **编码问题**：自动检测和处理字符编码
- **大文件处理**：分块读取和处理，避免内存溢出

## 5. 用户体验设计

### 5.1 配置界面设计

#### 5.1.1 基础配置步骤
1. **应用授权**：输入飞书应用ID和密钥
2. **数据选择**：选择要同步的数据类型
3. **同步设置**：配置同步模式和策略
4. **过滤规则**：设置包含/排除关键词（可选）

#### 5.1.2 界面交互流程
```mermaid
flowchart TD
    A[开始配置] --> B[填写飞书应用凭证]
    B --> C{验证凭证}
    C -->|成功| D[选择数据类型]
    C -->|失败| B
    D --> E[配置同步策略]
    E --> F[设置过滤规则]
    F --> G[测试连接]
    G --> H{测试结果}
    H -->|成功| I[保存配置]
    H -->|失败| G
    I --> J[开始同步]
```

### 5.2 同步状态反馈

#### 5.2.1 实时状态显示
- **连接状态**：显示与飞书的连接状态
- **同步进度**：显示当前同步进度和剩余时间
- **错误信息**：清晰的错误提示和解决建议

#### 5.2.2 同步报告
- **同步结果统计**：成功/失败/跳过的文档数量
- **错误日志**：详细的错误信息和处理建议
- **下次同步时间**：根据配置显示下次自动同步时间

## 6. 安全与隐私

### 6.1 数据安全
- **凭证加密存储**：使用Dify的secret-input类型安全存储凭证
- **HTTPS通信**：所有API调用使用HTTPS加密传输
- **权限最小化**：只请求必要的飞书应用权限

### 6.2 隐私保护
- **数据本地处理**：文档处理在插件内部完成，不经过第三方
- **选择性同步**：用户可精确控制同步哪些数据
- **审计日志**：记录所有数据访问和处理操作

## 7. 性能优化

### 7.1 API调用优化
- **批量处理**：合并多个文档的获取请求
- **缓存机制**：缓存文档元数据，减少重复调用
- **频率控制**：遵守飞书API的频率限制

### 7.2 内存管理
- **流式处理**：大文档分块读取和处理
- **及时释放**：处理完成后及时释放内存
- **并发控制**：限制并发处理数量

## 8. 测试策略

### 8.1 单元测试
- **API客户端测试**：模拟飞书API响应
- **数据转换测试**：验证各种格式的转换结果
- **同步逻辑测试**：测试全量和增量同步逻辑

### 8.2 集成测试
- **端到端测试**：完整的同步流程测试
- **错误场景测试**：各种异常情况的处理
- **性能测试**：大数据量下的性能表现

## 9. 发布计划

### 9.1 版本规划

**v0.1.0 (MVP版本)**：
- [x] 基础授权功能
- [x] 飞书文档同步
- [x] 基础格式转换
- [ ] 简单的同步策略

**v0.2.0 (功能完善)**：
- [ ] Wiki知识库支持
- [ ] 增量同步功能
- [ ] 高级过滤配置
- [ ] 错误处理优化

**v0.3.0 (体验优化)**：
- [ ] 表格数据支持
- [ ] 批量操作优化
- [ ] 详细同步报告
- [ ] 性能监控

### 9.2 上线检查清单
- [ ] 完成所有核心功能开发
- [ ] 通过功能测试和安全测试
- [ ] 完善文档和用户指南
- [ ] 准备示例配置和FAQ
- [ ] 提交Dify插件市场审核

## 10. 成功指标

### 10.1 技术指标
- **同步成功率**：≥95%
- **API响应时间**：≤2秒
- **内存使用**：≤256MB
- **错误率**：≤1%

### 10.2 用户指标
- **配置完成时间**：≤5分钟
- **用户满意度**：≥4.5/5
- **支持工单数量**：≤5/月
- **功能使用率**：≥80%

## 11. 风险评估与应对

### 11.1 技术风险
| 风险 | 概率 | 影响 | 应对措施 |
|------|------|------|----------|
| 飞书API变更 | 中 | 高 | 版本兼容性设计，及时跟进API更新 |
| 大文件处理失败 | 中 | 中 | 分块处理机制，错误重试 |
| 性能瓶颈 | 低 | 中 | 性能监控，优化算法 |

### 11.2 业务风险
| 风险 | 概率 | 影响 | 应对措施 |
|------|------|------|----------|
| 权限问题 | 高 | 高 | 详细权限说明，清晰的错误提示 |
| 用户使用门槛 | 中 | 中 | 简化配置流程，完善文档 |
| 竞品替代 | 低 | 低 | 持续功能迭代，提升用户体验 |

---

*文档版本：v1.0*
*最后更新：2025-01-04*
*负责人：ztxiao*