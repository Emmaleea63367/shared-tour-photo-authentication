"""授权流程里使用的异常。"""


class AlbumError(Exception):
    """业务规则被违反时的基类。"""


class AuthError(AlbumError):
    """调用身份没有执行该操作的资格。"""


class VerificationError(AlbumError):
    """报名方关系核实未通过，不能认领。"""
