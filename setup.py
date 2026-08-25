import sys

from setuptools import setup

try:
    from pybind11.setup_helpers import Pybind11Extension, build_ext
except ImportError:
    print("pybind11 is required to build pyheatshrink", file=sys.stderr)
    raise

ext = Pybind11Extension(
    "pyheatshrink._core",
    sources=[
        "pyheatshrink/_core.cpp",
        "heatshrink/heatshrink_encoder.c",
        "heatshrink/heatshrink_decoder.c",
    ],
    include_dirs=["heatshrink"],
    extra_compile_args=["-O3"],
    define_macros=[("HEATSHRINK_DYNAMIC_ALLOC", "1")],
    cxx_std=14,
)

setup(
    name="pyheatshrink",
    version="0.1.0",
    description="Streaming heatshrink compression bindings for Python",
    author="DCZYewen",
    author_email="lzhallinone@outlook.com",
    url="https://github.com/DCZYewen/pyheatshrink2",
    license="MIT",
    license_files=["LICENSE"],
    long_description=open("README.md", encoding="utf-8").read(),
    long_description_content_type="text/markdown",
    packages=["pyheatshrink"],
    ext_modules=[ext],
    cmdclass={"build_ext": build_ext},
    python_requires=">=3.8,<3.13",
    classifiers=[
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "License :: OSI Approved :: MIT License",
        "Operating System :: POSIX :: Linux",
        "Operating System :: MacOS",
        "Topic :: System :: Archiving :: Compression",
    ],
    zip_safe=False,
)
