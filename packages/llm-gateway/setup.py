from setuptools import setup, find_packages

setup(
    name="llm-gateway",
    version="1.3.0",
    packages=find_packages(),
    install_requires=["openai>=1.57.0", "structlog>=24.0.0"],
)
