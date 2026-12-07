from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


# 웹·앱이 쓰는 camelCase 로 주고받는 DTO 의 공통 부모 (PopularProductDTO 와 같은 방식)
class CamelDTO(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)
