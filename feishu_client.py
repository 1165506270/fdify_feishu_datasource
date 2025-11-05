import requests
import json
import time
import logging
from typing import Optional, List, Dict, Any, Union
from urllib.parse import urlencode

# 需要导入asyncio
import asyncio

# 配置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class FeishuClient:
    """飞书开放平台API客户端"""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.access_token = None
        self.token_expire_time = 0
        self.token_promise = None  # 防止并发刷新token

        # 创建requests session
        self.session = requests.Session()
        self.session.headers.update({
            'Content-Type': 'application/json'
        })

    def _log_request(self, method: str, url: str, **kwargs):
        """记录请求日志"""
        logger.debug(f'飞书API请求: {method.upper()} {url}')

    def _log_response(self, response):
        """记录响应日志"""
        logger.debug(f'飞书API响应: {response.status_code} {response.url}')

    def _log_api_error(self, operation: str, error: Exception, **context):
        """记录API错误日志"""
        logger.error(f'{operation} API错误: {str(error)}')
        if context:
            logger.debug(f'错误上下文: {context}')

    async def get_access_token(self) -> str:
        """获取租户访问令牌（带并发控制）"""
        now = int(time.time() * 1000)

        # 检查token是否仍然有效（提前5分钟刷新）
        if self.access_token and self.token_expire_time > now + 300000:
            return self.access_token

        # 防止并发刷新token
        if self.token_promise:
            return await self.token_promise

        self.token_promise = self._refresh_token()

        try:
            token = await self.token_promise
            return token
        finally:
            self.token_promise = None

    async def _refresh_token(self) -> str:
        """实际刷新token的方法"""
        now = int(time.time() * 1000)

        try:
            url = f"{self.config['baseUrl']}/open-apis/auth/v3/tenant_access_token/internal"
            data = {
                'app_id': self.config['appId'],
                'app_secret': self.config['appSecret']
            }

            response = self.session.post(url, json=data)
            result = response.json()

            if result.get('code') != 0:
                raise Exception(f"获取飞书access_token失败: {result.get('msg')} (错误码: {result.get('code')})")

            self.access_token = result['tenant_access_token']
            self.token_expire_time = now + (result['expire'] - 60) * 1000  # 提前1分钟过期

            logger.info(f'飞书access_token刷新成功，过期时间: {self.token_expire_time}')

            return self.access_token
        except Exception as error:
            self._log_api_error('飞书刷新token', error)
            # 清除无效的token
            self.access_token = None
            self.token_expire_time = 0
            raise error

    async def request(self, method: str, url: str, data: Optional[Dict] = None,
                     params: Optional[Dict] = None, retry_count: int = 0) -> Dict[str, Any]:
        """发起API请求（自动处理认证和错误）"""
        max_retries = 2

        try:
            token = await self.get_access_token()

            full_url = f"{self.config['baseUrl']}{url}"
            headers = {'Authorization': f'Bearer {token}'}

            self._log_request(method, full_url)

            if method.upper() == 'GET':
                response = self.session.get(full_url, params=params, headers=headers)
            elif method.upper() == 'POST':
                response = self.session.post(full_url, json=data, params=params, headers=headers)
            elif method.upper() == 'PUT':
                response = self.session.put(full_url, json=data, params=params, headers=headers)
            elif method.upper() == 'DELETE':
                response = self.session.delete(full_url, params=params, headers=headers)
            else:
                raise ValueError(f"不支持的HTTP方法: {method}")

            self._log_response(response)
            result = response.json()

            return result
        except Exception as error:
            # 处理token过期
            if hasattr(error, 'response') and error.response.status_code == 401 and self.access_token and retry_count == 0:
                logger.warning('飞书token可能过期，尝试重新获取')
                self.access_token = None
                self.token_expire_time = 0
                return await self.request(method, url, data, params, retry_count + 1)

            # 处理限流错误
            if hasattr(error, 'response') and error.response.status_code == 429 and retry_count < max_retries:
                retry_after = 5  # 默认5秒后重试
                if hasattr(error.response, 'headers') and 'retry-after' in error.response.headers:
                    retry_after = int(error.response.headers['retry-after'])

                logger.warning(f'飞书API限流，{retry_after}秒后重试 [{retry_count + 1}/{max_retries}]')
                await asyncio.sleep(retry_after)
                return await self.request(method, url, data, params, retry_count + 1)

            # 处理服务器错误（5xx）
            if hasattr(error, 'response') and error.response.status_code >= 500 and retry_count < max_retries:
                logger.warning(f'飞书API服务器错误，重试中 [{retry_count + 1}/{max_retries}]')
                await asyncio.sleep(2 ** retry_count)  # 指数退避
                return await self.request(method, url, data, params, retry_count + 1)

            raise error

    async def get_wiki_nodes(self, last_run_timestamp: Optional[int] = None,
                           page_size: int = 50, page_token: Optional[str] = None) -> Dict[str, Any]:
        """获取知识库节点列表"""
        try:
            params = {
                'space_id': self.config['wikiSpaceId'],
                'page_size': page_size
            }

            if page_token:
                params['page_token'] = page_token

            response = await self.request('GET', f"/open-apis/wiki/v2/spaces/{self.config['wikiSpaceId']}/nodes",
                                       params=params)

            if response.get('code') != 0:
                raise Exception(f"获取知识库节点失败: {response.get('msg')}")

            items = response.get('data', {}).get('items', [])

            # 如果指定了时间戳，进行增量筛选
            if last_run_timestamp:
                items = [item for item in items if
                        int(time.mktime(time.strptime(item['obj_edit_time'], '%Y-%m-%dT%H:%M:%S.%fZ'))) > last_run_timestamp]

            logger.info(f'获取知识库节点成功，总数: {response.get("data", {}).get("total")}, 过滤后: {len(items)}')

            return {
                'items': items,
                'hasMore': response.get('data', {}).get('has_more', False),
                'pageToken': response.get('data', {}).get('page_token'),
                'total': response.get('data', {}).get('total', 0)
            }
        except Exception as error:
            self._log_api_error('飞书获取知识库节点', error)
            raise error

    async def get_document_content(self, document_id: str) -> str:
        """获取文档原始内容（Markdown格式）"""
        try:
            response = await self.request('GET', f"/open-apis/docx/v1/documents/{document_id}/raw_content")

            if response.get('code') != 0:
                raise Exception(f"获取文档内容失败: {response.get('msg')}")

            content = response.get('data', {}).get('content', '')
            logger.debug(f'获取文档内容成功，长度: {len(content)}')

            return content
        except Exception as error:
            self._log_api_error('飞书获取文档内容', error, document_id=document_id)
            raise error

    async def get_wiki_spaces(self) -> List[Dict[str, Any]]:
        """获取知识库列表"""
        try:
            response = await self.request('GET', '/open-apis/wiki/v2/spaces')

            if response.get('code') != 0:
                raise Exception(f"获取知识库列表失败: {response.get('msg')}")

            spaces = response.get('data', {}).get('items', [])
            logger.info(f'获取知识库列表成功，数量: {len(spaces)}')

            return spaces
        except Exception as error:
            self._log_api_error('飞书获取知识库列表', error)
            raise error

    async def get_wiki_space_info(self, space_id: str) -> Dict[str, Any]:
        """获取知识库详细信息"""
        try:
            response = await self.request('GET', f"/open-apis/wiki/v2/spaces/{space_id}")

            if response.get('code') != 0:
                raise Exception(f"获取知识库详情失败: {response.get('msg')}")

            return response.get('data', {})
        except Exception as error:
            self._log_api_error('飞书获取知识库详情', error, space_id=space_id)
            raise error

    async def get_all_wiki_nodes(self, space_id: str, parent_node_token: Optional[str] = None,
                               last_run_timestamp: Optional[int] = None) -> List[Dict[str, Any]]:
        """递归获取知识库下所有节点（包括子节点）"""
        try:
            all_nodes = []
            page_token = None
            page_count = 0

            while True:
                page_count += 1
                logger.debug(f'获取第 {page_count} 页节点列表，父节点: {parent_node_token}')

                params = {
                    'space_id': space_id,
                    'page_size': 50
                }

                if page_token:
                    params['page_token'] = page_token

                if parent_node_token:
                    params['parent_node_token'] = parent_node_token

                response = await self.request('GET', f"/open-apis/wiki/v2/spaces/{space_id}/nodes",
                                           params=params)

                if response.get('code') != 0:
                    raise Exception(f"获取知识库节点失败: {response.get('msg')}")

                items = response.get('data', {}).get('items', [])
                all_nodes.extend(items)

                # 递归获取子节点
                for item in items:
                    if item.get('has_child'):
                        child_nodes = await self.get_all_wiki_nodes(space_id, item['node_token'], last_run_timestamp)
                        all_nodes.extend(child_nodes)

                has_more = response.get('data', {}).get('has_more', False)
                if has_more:
                    page_token = response.get('data', {}).get('page_token')
                    # 请求延迟
                    if 'requestDelay' in self.config.get('sync', {}):
                        await asyncio.sleep(self.config['sync']['requestDelay'])
                else:
                    break

            logger.info(f'递归获取知识库节点完成，总数: {len(all_nodes)}, 页数: {page_count}')

            return all_nodes
        except Exception as error:
            self._log_api_error('飞书递归获取知识库节点', error, space_id=space_id, parent_node_token=parent_node_token)
            raise error

    async def create_export_task(self, file_extension: str, token: str, export_type: str = 'docx') -> Dict[str, Any]:
        """创建文档导出任务"""
        try:
            data = {
                'file_extension': file_extension,
                'token': token,
                'type': export_type
            }

            response = await self.request('POST', '/open-apis/drive/v1/export_tasks', data=data)

            if response.get('code') != 0:
                # 处理权限错误
                if response.get('code') == 1069902:
                    error = Exception(f"无阅读或导出权限: {response.get('msg')}")
                    error.code = 1069902
                    raise error
                raise Exception(f"创建导出任务失败: {response.get('msg')}")

            logger.debug(f'创建导出任务成功，ticket: {response.get("data", {}).get("ticket")}')

            return response.get('data', {})
        except Exception as error:
            self._log_api_error('飞书创建导出任务', error, token=token, type=export_type)
            raise error

    async def query_export_task(self, ticket: str, token: str) -> Dict[str, Any]:
        """查询导出任务状态"""
        try:
            response = await self.request('GET', f"/open-apis/drive/v1/export_tasks/{ticket}?token={token}")

            if response.get('code') != 0:
                raise Exception(f"查询导出任务失败: {response.get('msg')}")

            return response.get('data', {})
        except Exception as error:
            self._log_api_error('飞书查询导出任务', error, ticket=ticket, token=token)
            raise error

    async def get_document_blocks(self, document_id: str) -> List[Dict[str, Any]]:
        """获取文档所有块"""
        try:
            all_blocks = []
            page_token = None
            has_more = True

            while has_more:
                params = {'page_size': 500}
                if page_token:
                    params['page_token'] = page_token

                url = f"/open-apis/docx/v1/documents/{document_id}/blocks/{document_id}/children"
                response = await self.request('GET', url, params=params)

                if response.get('code') == 0:
                    items = response.get('data', {}).get('items', [])
                    all_blocks.extend(items)

                    has_more = response.get('data', {}).get('has_more', False)
                    page_token = response.get('data', {}).get('page_token')

                    logger.debug(f'获取文档块，当前批次: {len(items)}, 总块数: {len(all_blocks)}')
                else:
                    raise Exception(f"获取文档块失败: {response.get('msg')}")

            logger.info(f'获取文档所有块完成，总数: {len(all_blocks)}')

            return all_blocks
        except Exception as error:
            self._log_api_error('飞书获取文档块', error, document_id=document_id)
            raise error

    async def get_document_content_with_image_tokens(self, document_id: str) -> str:
        """将文档块转换为Markdown格式（包含图片token）"""
        try:
            logger.info(f'开始获取文档内容（包含图片token）: {document_id}')

            # 1. 获取纯文本内容作为基础
            raw_content = await self.get_document_content(document_id)

            # 2. 获取文档块结构
            blocks = await self.get_document_blocks(document_id)

            # 3. 提取图片块
            image_blocks = [block for block in blocks if block.get('block_type') == 27]  # 27 = Image Block

            if not image_blocks:
                logger.info(f'文档中没有图片: {document_id}')
                return raw_content

            logger.info(f'找到图片块，数量: {len(image_blocks)}')

            # 4. 在文档中查找图片文件名并替换为带token的格式
            processed_content = raw_content

            # 按顺序替换每个图片文件名
            token_index = 0
            import re
            image_file_pattern = r'^([^\n]*\.(jpg|jpeg|png|gif|bmp|webp|svg))$'

            def replace_image(match):
                nonlocal token_index
                if token_index < len(image_blocks):
                    token = image_blocks[token_index].get('image', {}).get('token')
                    token_index += 1
                    if token:
                        logger.debug(f'替换图片文件名: {match.group(1)} -> token: {token}')
                        return f'![{match.group(1)}](file_token_{token})'
                return match.group(0)

            processed_content = re.sub(image_file_pattern, replace_image, processed_content, flags=re.MULTILINE | re.IGNORECASE)

            logger.info(f'文档内容处理完成，原长度: {len(raw_content)}, 处理后长度: {len(processed_content)}')

            return processed_content
        except Exception as error:
            self._log_api_error('飞书获取文档内容（包含图片token）', error, document_id=document_id)
            raise error

    async def export_document(self, document_id: str, export_format: str = 'docx') -> bytes:
        """导出文档（完整流程，包含创建任务、轮询状态、下载文件）"""
        try:
            logger.info(f'开始导出文档: {document_id}, 格式: {export_format}')

            # 1. 创建导出任务
            export_task = await self.create_export_task(export_format, document_id, export_format)

            if not export_task or not export_task.get('ticket'):
                raise Exception('创建导出任务失败，未返回ticket')

            # 2. 轮询导出任务状态
            job_status = 1  # 1: 初始化, 2: 处理中, 0: 成功
            attempts = 0
            max_attempts = 60  # 最多等待60次，每次300ms，总共约18秒

            while job_status != 0 and attempts < max_attempts:
                attempts += 1

                task_result = await self.query_export_task(export_task['ticket'], document_id)
                job_status = task_result.get('result', {}).get('job_status')

                logger.debug(f'导出任务状态检查 [{attempts}/{max_attempts}], 状态: {job_status}')

                if job_status == 0:
                    # 导出成功，下载文件
                    return await self.download_exported_file(task_result['result']['file_token'])
                elif job_status in [1, 2]:
                    # 初始化或处理中，等待后重试
                    await asyncio.sleep(0.3)
                else:
                    # 其他状态，视为失败
                    raise Exception(f"导出任务失败: {task_result.get('result', {}).get('job_error_msg')}")

            raise Exception(f"导出任务超时，已等待 {attempts} 次")
        except Exception as error:
            self._log_api_error('飞书导出文档', error, document_id=document_id, export_format=export_format)
            raise error

    async def download_exported_file(self, file_token: str) -> bytes:
        """下载导出的文件"""
        try:
            token = await self.get_access_token()

            url = f"{self.config['baseUrl']}/open-apis/drive/v1/export_tasks/file/{file_token}/download"
            headers = {'Authorization': f'Bearer {token}'}

            response = requests.get(url, headers=headers, timeout=self.config.get('sync', {}).get('fileDownloadTimeout', 30))
            response.raise_for_status()

            logger.debug(f'导出文件下载成功，token: {file_token}, 大小: {len(response.content)}')

            return response.content
        except Exception as error:
            self._log_api_error('飞书下载导出文件', error, file_token=file_token)
            raise error

    async def get_temp_download_urls(self, file_tokens: Union[str, List[str]]) -> List[Dict[str, Any]]:
        """获取素材临时下载链接"""
        try:
            token = await self.get_access_token()
            tokens = file_tokens if isinstance(file_tokens, list) else [file_tokens]

            # 构建查询参数
            params = {'file_tokens': tokens}

            url = f"{self.config['baseUrl']}/open-apis/drive/v1/medias/batch_get_tmp_download_url"
            headers = {'Authorization': f'Bearer {token}'}

            response = requests.get(url, params=params, headers=headers)
            result = response.json()

            logger.info(f'获取临时下载链接API响应，code: {result.get("code")}, url数量: {len(result.get("data", {}).get("tmp_download_urls", []))}')

            if result.get('code') == 0:
                return result.get('data', {}).get('tmp_download_urls', [])
            else:
                raise Exception(f"获取临时下载链接失败: {result.get('msg')} (code: {result.get('code')})")
        except Exception as error:
            self._log_api_error('飞书获取临时下载链接', error, file_tokens=file_tokens)
            raise error

    async def download_media(self, file_token: str) -> bytes:
        """下载媒体文件（使用临时下载链接）"""
        try:
            # 1. 先获取临时下载链接
            tmp_urls = await self.get_temp_download_urls(file_token)

            if not tmp_urls:
                raise Exception('未获取到临时下载链接')

            tmp_url = tmp_urls[0]['tmp_download_url']

            # 2. 使用临时链接下载
            response = requests.get(tmp_url, timeout=self.config.get('sync', {}).get('imageDownloadTimeout', 30))
            response.raise_for_status()

            logger.debug(f'飞书媒体文件下载成功，token: {file_token}, 大小: {len(response.content)}')

            return response.content
        except Exception as error:
            self._log_api_error('飞书下载媒体文件', error, file_token=file_token)
            raise error

    async def download_from_url(self, url: str) -> bytes:
        """从URL下载文件"""
        try:
            response = requests.get(url, timeout=self.config.get('sync', {}).get('imageDownloadTimeout', 30))
            response.raise_for_status()

            logger.debug(f'从URL下载文件成功，大小: {len(response.content)}')

            return response.content
        except Exception as error:
            self._log_api_error('从URL下载文件', error, url=url[:100] + '...')
            raise error

    async def get_all_document_ids(self, last_run_timestamp: Optional[int] = None,
                                 sync_type: str = 'wiki', folder_token: Optional[str] = None) -> List[Dict[str, Any]]:
        """获取所有需要同步的文档ID列表（支持知识库和个人空间）"""
        logger.info(f'开始获取所有需要同步的文档ID，时间戳: {last_run_timestamp}, 类型: {sync_type}')

        try:
            if sync_type == 'wiki':
                # 知识库模式
                if not self.config.get('wikiSpaceId'):
                    raise Exception('知识库模式需要配置 wikiSpaceId')

                all_document_ids = await self._get_wiki_document_ids(last_run_timestamp)
            elif sync_type == 'cloudDoc':
                # 个人空间模式
                if not folder_token:
                    raise Exception('个人空间模式需要提供 folderToken')

                all_document_ids = await self._get_cloud_document_ids(folder_token, last_run_timestamp)
            else:
                raise Exception(f"不支持的同步类型: {sync_type}")

            logger.info(f'获取所有文档ID完成，总数: {len(all_document_ids)}, 类型: {sync_type}')

            return all_document_ids
        except Exception as error:
            logger.error(f'获取文档ID列表失败: {str(error)}, 类型: {sync_type}')
            raise error

    async def _get_wiki_document_ids(self, last_run_timestamp: Optional[int] = None) -> List[Dict[str, Any]]:
        """获取知识库文档ID列表"""
        nodes = await self.get_all_wiki_nodes(self.config['wikiSpaceId'], None, last_run_timestamp)

        result = []
        for item in nodes:
            if last_run_timestamp:
                edit_time = int(time.mktime(time.strptime(item['obj_edit_time'], '%Y-%m-%dT%H:%M:%S.%fZ')))
                if edit_time < last_run_timestamp:
                    continue

            if item.get('obj_type') == 'docx' and item.get('obj_token'):
                result.append({
                    'documentId': item['obj_token'],
                    'title': item.get('title') or item.get('obj_name') or item.get('name'),
                    'editTime': item['obj_edit_time'],
                    'nodeToken': item['node_token'],
                    'parentToken': item.get('parent_node_token')
                })

        return result

    async def _get_cloud_document_ids(self, folder_token: str, last_run_timestamp: Optional[int] = None) -> List[Dict[str, Any]]:
        """获取个人空间云文档ID列表"""
        cloud_docs = await self.get_folder_all_cloud_docs(folder_token, last_run_timestamp)

        return [{
            'documentId': doc['token'],
            'title': doc['name'],
            'editTime': doc.get('updated_time') or doc.get('created_time'),
            'folderToken': doc.get('parent_token')
        } for doc in cloud_docs if doc.get('type') == 'docx' and doc.get('token')]

    async def get_folder_meta(self, folder_token: str) -> Dict[str, Any]:
        """获取文件夹元信息"""
        try:
            response = await self.request('GET', f"/open-apis/drive/explorer/v2/folder/{folder_token}/meta")

            if response.get('code') != 0:
                raise Exception(f"获取文件夹信息失败: {response.get('msg')}")

            return response.get('data', {})
        except Exception as error:
            self._log_api_error('飞书获取文件夹信息', error, folder_token=folder_token)
            raise error

    async def get_cloud_doc_list(self, folder_token: str, page_token: Optional[str] = None) -> Dict[str, Any]:
        """获取个人空间云文档列表"""
        try:
            params = {
                'folder_token': folder_token,
                'page_size': 50
            }

            if page_token:
                params['page_token'] = page_token

            response = await self.request('GET', '/open-apis/drive/v1/files', params=params)

            if response.get('code') != 0:
                raise Exception(f"获取云文档列表失败: {response.get('msg')}")

            return {
                'files': response.get('data', {}).get('files', []),
                'hasMore': response.get('data', {}).get('has_more', False),
                'pageToken': response.get('data', {}).get('page_token')
            }
        except Exception as error:
            self._log_api_error('飞书获取云文档列表', error, folder_token=folder_token)
            raise error

    async def get_folder_all_cloud_docs(self, folder_token: str, last_run_timestamp: Optional[int] = None) -> List[Dict[str, Any]]:
        """递归获取文件夹下所有云文档"""
        try:
            all_docs = []
            page_token = None
            page_count = 0

            while True:
                page_count += 1
                logger.debug(f'获取第 {page_count} 页云文档列表，文件夹: {folder_token}')

                result = await self.get_cloud_doc_list(folder_token, page_token)
                files = result['files']

                # 增量筛选
                if last_run_timestamp:
                    filtered_files = []
                    for file in files:
                        update_time = file.get('updated_time') or file.get('created_time')
                        if int(time.mktime(time.strptime(update_time, '%Y-%m-%dT%H:%M:%S.%fZ'))) > last_run_timestamp:
                            filtered_files.append(file)
                    files = filtered_files

                all_docs.extend(files)

                # 递归获取子文件夹
                for file in files:
                    if file.get('type') == 'folder':
                        child_docs = await self.get_folder_all_cloud_docs(file['token'], last_run_timestamp)
                        all_docs.extend(child_docs)

                if result['hasMore']:
                    page_token = result['pageToken']
                    # 请求延迟
                    if 'requestDelay' in self.config.get('sync', {}):
                        await asyncio.sleep(self.config['sync']['requestDelay'])
                else:
                    break

            logger.info(f'递归获取云文档完成，总数: {len(all_docs)}, 页数: {page_count}')

            return all_docs
        except Exception as error:
            self._log_api_error('飞书递归获取云文档', error, folder_token=folder_token)
            raise error

    @staticmethod
    def sleep(ms: int):
        """休眠指定毫秒数"""
        time.sleep(ms / 1000.0)

