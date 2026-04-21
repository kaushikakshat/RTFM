from setuptools import setup, find_packages

with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="rtfm-cli",
    version="1.0.0",
    description="Red Team Field Manual v2 — Command Retrieval CLI",
    long_description=long_description,
    long_description_content_type="text/markdown",
    python_requires=">=3.10",
    packages=find_packages(),
    install_requires=[
        "click>=8.1.0",
        "rich>=13.0.0",
        "pdfplumber>=0.10.0",
        "rapidfuzz>=3.0.0",
    ],
    entry_points={
        "console_scripts": [
            "rtfm=rtfm.cli:main",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Environment :: Console",
        "Topic :: Security",
        "Topic :: Utilities",
    ],
)
