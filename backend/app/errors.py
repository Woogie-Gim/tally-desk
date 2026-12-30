class UserError(Exception):
    """사용자에게 그대로 보여줄 수 있는 오류. 원인과 해결 방법을 나눠 담고 셀 값은 넣지 않음."""

    def __init__(self, code: str, message: str, solution: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.solution = solution
