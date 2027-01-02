import torch

torch.manual_seed(42)

# 模拟两个句子，每个句子三个Token
# 每个Token对应4维向量
x = torch.randn(2, 3, 4)

# 线性变换矩阵
w = torch.randn(4, 6)

# 矩阵乘法
y = x @ w

print("x:", x.shape)
print("w:", w.shape)
print("y:", y.shape)

# 维度变换
z = y.reshape(2, 3, 2, 3)

print("reshape:", z.shape)

z = z.transpose(1, 2)

print("transpose:", z.shape)