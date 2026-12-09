import argparse
from pathlib import Path
import time
import gymnasium as gym
import torch
from torch import nn
from stable_baselines3 import PPO
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor
from stable_baselines3.common.vec_env import DummyVecEnv
from stable_baselines3.common.monitor import Monitor
from stable_baselines3.common.logger import configure
from sim import CFG, Elevator


class SharedMLP(BaseFeaturesExtractor):
    def __init__(self, observation_space):
        super().__init__(observation_space,128)
        self.net = nn.Sequential(nn.Linear(42,128),nn.ReLU(),nn.Linear(128,128),nn.ReLU())

    def forward(self, observations):
        return self.net(observations)


def run(weight, seed, pilot):
    out = Path("runs") / ("pilot" if pilot else f"lambda{weight}_seed{seed}")
    out.mkdir(parents=True,exist_ok=True)
    def factory():
        return gym.wrappers.TransformReward(Monitor(Elevator(weight,training=True)), lambda reward: reward/50)
    vec = DummyVecEnv([factory]*16)
    model = PPO("MlpPolicy",vec,n_steps=128,batch_size=64,n_epochs=4,learning_rate=.0003,
                gamma=.99,device="cpu",seed=seed,policy_kwargs=dict(features_extractor_class=SharedMLP,net_arch=[]))
    model.set_logger(configure(str(out),["csv"]))
    start = time.perf_counter()
    model.learn(2048 if pilot else CFG["steps"])
    model.save(out/"ppo")
    (out/"policy.txt").write_text(str(model.policy),encoding="utf8")
    print(out,model.num_timesteps,round(time.perf_counter()-start,2),"seconds",flush=True)
    if pilot:
        obs = vec.reset()
        actions,_ = model.predict(obs)
        print("pilot actions",actions.tolist(),"obs",obs.shape,flush=True)
    vec.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pilot",action="store_true")
    args = parser.parse_args()
    torch.set_num_threads(1)
    if args.pilot:
        run(0,71,True)
    else:
        for w in CFG["lambdas"]:
            for s in CFG["seeds"]:
                run(w,s,False)
