"""Text that PostgreSQL can hold."""
from typing import Annotated

from pydantic import StringConstraints

# A text column refuses the zero byte, and a query that carries one fails
Text = Annotated[str, StringConstraints(pattern=r"^[^\x00]*$")]
