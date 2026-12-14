"""Pre-admission technical fixture. Arbitrary data only; never a domain result."""
import io
import json
import pickle
import platform
import numpy as np
import sklearn
import torch
from sklearn.linear_model import LogisticRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from torch import nn


class DeepSets(nn.Module):
    def __init__(self):
        super().__init__()
        self.phi = nn.Sequential(nn.Linear(4, 8), nn.Tanh())
        self.rho = nn.Linear(12, 1)

    def forward(self, x, mask):
        h = self.phi(x)
        z = (h * mask[..., None]).sum(1) / mask.sum(1, keepdim=True).clamp_min(1)
        return self.rho(torch.cat([x, z[:, None, :].expand(-1, x.size(1), -1)], -1)).squeeze(-1)


class GRU(nn.Module):
    def __init__(self):
        super().__init__()
        self.gru = nn.GRU(4, 8, batch_first=True)
        self.head = nn.Linear(8, 1)

    def forward(self, x):
        return self.head(self.gru(x)[0]).squeeze(-1)


class TCN(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv = nn.Conv1d(4, 8, 3)
        self.head = nn.Conv1d(8, 1, 1)

    def forward(self, x):
        z = nn.functional.pad(x.transpose(1, 2), (2, 0))
        return self.head(torch.tanh(self.conv(z))).squeeze(1)


class GNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.a = nn.Linear(8, 8)
        self.b = nn.Linear(16, 8)
        self.head = nn.Linear(8, 1)

    def forward(self, x, adj):
        w = adj / adj.sum(-1, keepdim=True).clamp_min(1)
        h = torch.tanh(self.a(torch.cat([x, w @ x], -1)))
        h = torch.tanh(self.b(torch.cat([h, w @ h], -1)))
        return self.head(h).squeeze(-1)


def torch_check(cls, args):
    model = cls()
    before = [p.detach().clone() for p in model.parameters()]
    opt = torch.optim.SGD(model.parameters(), lr=0.03)
    y = model(*args)
    loss = (y - 0.25).square().mean()
    loss.backward()
    opt.step()
    changed = any(not torch.equal(a, b) for a, b in zip(before, model.parameters()))
    with torch.no_grad():
        pred = model(*args)
        buffer = io.BytesIO()
        torch.save(model.state_dict(), buffer)
        clone = cls()
        clone.load_state_dict(torch.load(io.BytesIO(buffer.getvalue()), weights_only=True))
        assert torch.isfinite(pred).all() and changed
        assert torch.allclose(pred, clone(*args))
    return model, {"fit": True, "updated": changed, "reload": True, "finite": True, "parameters": sum(p.numel() for p in model.parameters()), "artifact_bytes": len(buffer.getvalue())}


def main():
    torch.manual_seed(42)
    torch.set_num_threads(1)
    rng = np.random.default_rng(42)
    x = rng.normal(size=(128, 4))
    y = (x[:, 0] + x[:, 1] * x[:, 2] > 0).astype(int)
    models = {"linear": LogisticRegression(random_state=42), "tree": DecisionTreeClassifier(max_depth=4, random_state=42), "rf": RandomForestClassifier(n_estimators=8, max_depth=4, random_state=42, n_jobs=1), "gbdt": HistGradientBoostingClassifier(max_iter=12, random_state=42), "mlp": MLPClassifier(hidden_layer_sizes=(8,), solver="lbfgs", max_iter=300, random_state=42)}
    result = {}
    for name, model in models.items():
        model.fit(x, y)
        blob = pickle.dumps(model)
        pred = model.predict_proba(x[:8])
        assert np.isfinite(pred).all() and np.array_equal(pred, pickle.loads(blob).predict_proba(x[:8]))
        result[name] = {"fit": True, "reload": True, "finite": True, "artifact_bytes": len(blob)}
    s = torch.randn(3, 5, 4)
    mask = torch.tensor([[1,1,1,0,0],[1,1,1,1,0],[1,1,1,1,1]], dtype=torch.float32)
    seq = torch.randn(3, 7, 4)
    adj = torch.eye(5).repeat(3, 1, 1)
    for i in range(4):
        adj[:, i, i+1] = adj[:, i+1, i] = 1
    for name, cls, args in [("deep_sets", DeepSets, (s, mask)), ("gru", GRU, (seq,)), ("tcn", TCN, (seq,)), ("gnn", GNN, (s, adj))]:
        model, row = torch_check(cls, args)
        with torch.no_grad():
            if name == "deep_sets":
                p = torch.tensor([2,0,4,1,3])
                assert torch.allclose(model(s[:, p], mask[:, p]), model(s, mask)[:, p], atol=1e-6)
                altered = s.clone(); altered[mask == 0] += 10
                assert torch.allclose(model(altered, mask)[mask == 1], model(s, mask)[mask == 1], atol=1e-6)
                row["permutation_and_padding"] = True
            elif name in ("gru", "tcn"):
                later = seq.clone(); later[:, 4:] += 10
                assert torch.allclose(model(seq)[:, :4], model(later)[:, :4], atol=1e-6)
                row["prefix_causality"] = True
            else:
                p = torch.tensor([2,0,4,1,3])
                assert torch.allclose(model(s[:, p], adj[:, p][:, :, p]), model(s, adj)[:, p], atol=1e-6)
                row["permutation_equivariance"] = True
        result[name] = row
    print(json.dumps({"status":"TECHNICAL_FIXTURE_ONLY", "python":platform.python_version(), "numpy":np.__version__, "sklearn":sklearn.__version__, "torch":torch.__version__, "device":"cpu", "seed":42, "routes":result, "domain_training":"NOT_RUN", "workflow":"NOT_RUN", "independent_test":"NOT_ACCESSED_NOT_RUN"}, indent=2))


if __name__ == "__main__":
    main()
