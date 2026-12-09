"""todak/train_compare_models.py가 저장한 모델로 조산 확률을 계산합니다(추론은 CPU)."""
import json
import logging
import math
from functools import lru_cache
from pathlib import Path

import numpy as np

FOLDER = Path(__file__).parents[1] / "config" / "preterm_models"


class Ensemble:
    def __init__(self):
        import torch
        import xgboost as xgb
        from torch import nn

        self.torch, self.xgb = torch, xgb
        config = json.loads((FOLDER / "serving.json").read_text(encoding="utf-8"))
        self.config = config
        self.features, self.version = config["features"], config["version"]
        self.preterm_rate, self.cv_auc = config["preterm_rate"], config["cv_auc"]

        class Block(nn.Module):
            def __init__(self, width):
                super().__init__()
                self.body = nn.Sequential(nn.BatchNorm1d(width), nn.Linear(width, width), nn.ReLU(),
                                          nn.Dropout(0.2), nn.Linear(width, width))

            def forward(self, x):
                return x + self.body(x)

        inputs = len(self.features) * 2
        builders = {
            "logistic": lambda: nn.Linear(inputs, 1),
            "mlp": lambda: nn.Sequential(nn.Linear(inputs, 64), nn.ReLU(), nn.Dropout(0.2), nn.Linear(64, 32),
                                         nn.ReLU(), nn.Linear(32, 1)),
            "resnet": lambda: nn.Sequential(nn.Linear(inputs, 64), Block(64), Block(64), nn.ReLU(), nn.Linear(64, 1)),
        }
        self.nets, self.trees = {}, {}
        for key in config["members"]:
            if key in builders:
                saved = torch.load(FOLDER / f"{key}.pt", map_location="cpu", weights_only=True)
                net = builders[key]()
                net.load_state_dict(saved["state"])
                self.nets[key] = (net.eval(), np.array(saved["median"]), np.array(saved["mean"]), np.array(saved["std"]))
            else:
                booster = xgb.Booster(model_file=str(FOLDER / f"{key}.json"))
                booster.set_param({"device": "cpu"})
                self.trees[key] = booster
        self.median = next(iter(self.nets.values()))[1]

    def raw(self, X):
        outputs = {}
        for key, (net, median, mean, std) in self.nets.items():
            filled = np.where(np.isnan(X), median, X)
            data = np.hstack([(filled - mean) / std, np.isnan(X)])
            with self.torch.no_grad():
                outputs[key] = self.torch.sigmoid(net(self.torch.tensor(data, dtype=self.torch.float32))[:, 0]).numpy()
        for key, booster in self.trees.items():
            outputs[key] = booster.predict(self.xgb.DMatrix(X))
        final = self.config["final"]
        if final in outputs:
            return outputs[final]
        stack = np.column_stack([outputs[key] for key in self.config["members"]])
        if final == "voting":
            return stack.mean(1)
        meta = self.config["meta"]
        return 1 / (1 + np.exp(-(stack @ np.array(meta["coef"]) + meta["intercept"])))

    def predict(self, values):
        """(보정 확률, 항목별 기여, 결측 키). 기여 = 해당 값을 학습 중앙값으로 바꿨을 때의 log-odds 차이."""
        row = np.array([np.nan if values.get(key) is None else float(values[key]) for key in self.features])
        present = [i for i in range(len(row)) if not np.isnan(row[i])]
        batch = np.tile(row, (len(present) + 1, 1))
        for line, i in enumerate(present, start=1):
            batch[line, i] = self.median[i]
        output = np.clip(self.raw(batch), 1e-6, 1 - 1e-6)
        odds = [math.log(p / (1 - p)) for p in output]
        items = [{"key": self.features[i], "value": odds[0] - odds[line],
                  "direction": "increase" if odds[0] > odds[line] else "decrease"}
                 for line, i in enumerate(present, start=1)]
        calibration = self.config["calibration"]
        probability = float(np.interp(output[0], calibration["x"], calibration["y"]))
        return probability, items, [key for i, key in enumerate(self.features) if i not in present]


@lru_cache(maxsize=1)
def load_ensemble():
    if not (FOLDER / "serving.json").exists():
        return None
    try:
        return Ensemble()
    except Exception:  # 의존성이 없거나 파일이 손상되면 기존 모델을 사용
        logging.getLogger(__name__).exception("조산 앙상블 모델을 불러오지 못했습니다.")
        return None
