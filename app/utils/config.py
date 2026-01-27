import logging
import os
import json

logger = logging.getLogger(__name__)

class Config:
    def __init__(self, env):
        self.env = env
        self.config_file = f'app/utils/{env}.json'
        self.variables = {}

    def load_env(self):
        try:
            with open(self.config_file, 'r', encoding='utf-8') as f:
                json_data = json.load(f)
                for key, value in json_data.items():
                    self.set_env(key, value)                
        except FileNotFoundError:
            raise Exception(f'Configuration file {self.config_file} not found.')

    def set_env(self, key, value):
        self.variables[key] = value
        os.environ[key] = value
        logger.info(f'{key}: {value[-5:]}')

    def get_var(self, key, default=None):
        return self.variables.get(key, default)

    def delete_var(self, key):
        if key in self.variables:
            del self.variables[key]

    def clear(self):
        self.variables.clear()