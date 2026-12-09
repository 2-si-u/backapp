from sqlalchemy import BigInteger, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.postgresql import Base


class PregnancyBaseline(Base):
    """임신별 기본값 한 행. 산모가 등록한 원본과 의료진이 확인한 값을 분리합니다."""

    __tablename__ = "pregnancy_baselines"

    pregnancy_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("pregnancies.id", ondelete="CASCADE"), primary_key=True,
    )
    previous_births: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    previous_preterm_births: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    previous_miscarriages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    registered_values: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False, default=dict)
    clinical_values: Mapped[dict[str, float]] = mapped_column(JSONB, nullable=False, default=dict)

    def effective_values(self) -> dict[str, float]:
        return self.registered_values | self.clinical_values

    def pregnancy_history(self) -> dict[str, int]:
        return {
            "previous_births": self.previous_births,
            "previous_preterm_births": self.previous_preterm_births,
            "previous_miscarriages": self.previous_miscarriages,
        }
