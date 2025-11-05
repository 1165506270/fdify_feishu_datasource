# For online document, you can use the following code:
import logging
import asyncio
import sys
import os
from collections.abc import Generator
from typing import Any

from dify_plugin.entities.datasource import (
    DatasourceGetPagesResponse,
    DatasourceMessage,
    GetOnlineDocumentPageContentRequest,
    OnlineDocumentInfo,
)
from dify_plugin.interfaces.datasource.online_document import OnlineDocumentDatasource

from feishu_client import FeishuClient

logger = logging.getLogger(__name__)


class FeishuDataSource(OnlineDocumentDatasource):

    def _get_client(self) -> FeishuClient:
        """创建飞书客户端实例"""
        credentials = self.runtime.credentials

        # 从凭据中获取飞书配置
        config = {
            'baseUrl': credentials.get('base_url', 'https://open.feishu.cn'),
            'appId': credentials.get('app_id'),
            'appSecret': credentials.get('app_secret'),
            'wikiSpaceId': credentials.get('wiki_space_id'),
            'sync': {
                'requestDelay': credentials.get('request_delay', 0.2),
                'imageDownloadTimeout': credentials.get('image_download_timeout', 30),
                'fileDownloadTimeout': credentials.get('file_download_timeout', 30)
            }
        }

        return FeishuClient(config)

    def _get_pages(self, datasource_parameters: dict[str, Any]) -> DatasourceGetPagesResponse:
        """获取知识库中的所有文档页面"""
        try:
            client = self._get_client()

            # 获取凭据中的工作空间信息
            workspace_name = self.runtime.credentials.get("workspace_name", "feishu")
            workspace_id = self.runtime.credentials.get("workspace_id", "unknown")
            workspace_icon = self.runtime.credentials.get("workspace_icon", "")

            logger.info(f"开始获取飞书知识库文档，工作空间: {workspace_id}")

            # 使用异步运行获取所有文档
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            try:
                # 获取所有文档ID
                document_ids = loop.run_until_complete(
                    client.get_all_document_ids(sync_type='wiki')
                )

                logger.info(f"获取到 {len(document_ids)} 个文档")

                # 转换为 Dify 格式的页面
                pages = []
                for doc in document_ids:
                    page = OnlineDocumentPage(
                        page_name=doc.get('title', 'Untitled'),
                        page_id=doc.get('documentId', ''),
                        type="page",
                        last_edited_time=doc.get('editTime', ''),
                        parent_id=doc.get('parentToken', ''),
                        page_icon=None,
                    )
                    pages.append(page)

                # 创建在线文档信息
                online_document_info = OnlineDocumentInfo(
                    workspace_name=workspace_name,
                    workspace_icon=workspace_icon,
                    workspace_id=workspace_id,
                    pages=pages,
                    total=len(pages),
                )

                logger.info(f"成功构建文档信息，总计 {len(pages)} 个页面")

                return DatasourceGetPagesResponse(result=[online_document_info])

            finally:
                loop.close()

        except Exception as e:
            logger.error(f"获取飞书文档页面失败: {str(e)}")
            # 返回空结果而不是抛出异常
            empty_page = OnlineDocumentPage(
                page_name="Error",
                page_id="error",
                type="page",
                last_edited_time="",
                parent_id="",
                page_icon=None,
            )

            online_document_info = OnlineDocumentInfo(
                workspace_name=self.runtime.credentials.get("workspace_name", "feishu"),
                workspace_icon=self.runtime.credentials.get("workspace_icon", ""),
                workspace_id=self.runtime.credentials.get("workspace_id", "unknown"),
                pages=[empty_page],
                total=0,
            )
            return DatasourceGetPagesResponse(result=[online_document_info])

    def _get_content(self, page: GetOnlineDocumentPageContentRequest) -> Generator[DatasourceMessage, None, None]:
        """获取指定页面的内容"""
        try:
            client = self._get_client()
            page_id = page.page_id

            if not page_id or page_id == "error":
                yield self.create_variable_message("content", "无法获取文档内容")
                yield self.create_variable_message("page_id", page_id)
                yield self.create_variable_message("workspace_id", self.runtime.credentials.get("workspace_id", ""))
                return

            logger.info(f"开始获取文档内容: {page_id}")

            # 使用异步运行获取文档内容
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            try:
                # 获取文档内容（包含图片token）
                content = loop.run_until_complete(
                    client.get_document_content_with_image_tokens(page_id)
                )

                logger.info(f"成功获取文档内容，长度: {len(content)}")

                # 返回内容
                yield self.create_variable_message("content", content)
                yield self.create_variable_message("page_id", page_id)
                yield self.create_variable_message("workspace_id", self.runtime.credentials.get("workspace_id", ""))

            finally:
                loop.close()

        except Exception as e:
            logger.error(f"获取文档内容失败 {page.page_id}: {str(e)}")
            yield self.create_variable_message("content", f"获取文档内容失败: {str(e)}")
            yield self.create_variable_message("page_id", page.page_id)
            yield self.create_variable_message("workspace_id", self.runtime.credentials.get("workspace_id", ""))


# For website crawl, you can use the following code:
# from typing import Any, Generator

# from dify_plugin.entities.datasource import WebSiteInfo, WebSiteInfoDetail
# from dify_plugin.entities.tool import ToolInvokeMessage
# from dify_plugin.interfaces.datasource.website import WebsiteCrawlDatasource


# class FeishuDataSource(WebsiteCrawlDatasource):

#     def _get_website_crawl(
#         self, datasource_parameters: dict[str, Any]
#     ) -> Generator[ToolInvokeMessage, None, None]:

#         crawl_res = WebSiteInfo(web_info_list=[], status="", total=0, completed=0)
#         crawl_res.status = "processing"
#         yield self.create_crawl_message(crawl_res)

#         crawl_res.status = "completed"
#         crawl_res.web_info_list = [
#             WebSiteInfoDetail(
#                 title="",
#                 source_url="",
#                 description="",
#                 content="",
#             )
#         ]
#         crawl_res.total = 1
#         crawl_res.completed = 1

#         yield self.create_crawl_message(crawl_res)


# For online drive, you can use the following code:
# from collections.abc import Generator

# from dify_plugin.entities.datasource import (
#     DatasourceMessage,
#     OnlineDriveBrowseFilesRequest,
#     OnlineDriveBrowseFilesResponse,
#     OnlineDriveDownloadFileRequest,
#     OnlineDriveFile,
#     OnlineDriveFileBucket,
# )
# from dify_plugin.interfaces.datasource.online_drive import OnlineDriveDatasource


# class FeishuDataSource(OnlineDriveDatasource):

#     def _browse_files(
#         self, request: OnlineDriveBrowseFilesRequest
#     ) -> OnlineDriveBrowseFilesResponse:

#         credentials = self.runtime.credentials
#         bucket_name = request.bucket
#         prefix = request.prefix or ""  # Allow empty prefix for root folder; When you browse the folder, the prefix is the folder id
#         max_keys = request.max_keys or 10
#         next_page_parameters = request.next_page_parameters or {}

#         files = []
#         files.append(OnlineDriveFile(
#             id="", 
#             name="", 
#             size=0, 
#             type="folder" # or "file"
#         ))

#         return OnlineDriveBrowseFilesResponse(result=[
#             OnlineDriveFileBucket(
#                 bucket="", 
#                 files=files, 
#                 is_truncated=False, 
#                 next_page_parameters={}
#             )
#         ])

#     # if file.type is "file", the plugin will download the file content
#     def _download_file(self, request: OnlineDriveDownloadFileRequest) -> Generator[DatasourceMessage, None, None]:
#         credentials = self.runtime.credentials
#         file_id = request.id

#         file_content = bytes()
#         file_name = ""

#         mime_type = self._get_mime_type_from_filename(file_name)
        
#         yield self.create_blob_message(file_content, meta={
#             "file_name": file_name,
#             "mime_type": mime_type
#         })

#     def _get_mime_type_from_filename(self, filename: str) -> str:
#         """Determine MIME type from file extension."""
#         import mimetypes
#         mime_type, _ = mimetypes.guess_type(filename)
#         return mime_type or "application/octet-stream"