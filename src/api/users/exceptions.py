"""用户模块异常。"""


class AuthError(Exception):
    """登录失败、令牌无效，或账号已注销。"""


class UserConflictError(Exception):
    """邮箱已注册。"""


class UserNotFoundError(Exception):
    """用户不存在。"""


class UserStoreError(Exception):
    """用户库读写失败。"""
