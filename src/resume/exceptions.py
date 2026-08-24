"""简历解析对外可捕获的异常。"""


class ResumePipelineError(Exception):
    """抽取 / 解析的基类异常。"""


class UnsupportedDocumentError(ResumePipelineError):
    """不是文字型 PDF/DOCX，或后缀不支持（图片、.doc、扫描件等）。"""


class EmptyDocumentError(ResumePipelineError):
    """文件能打开但抽不出文本（例如无文字层的扫描 PDF）。"""
