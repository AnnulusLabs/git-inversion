from setuptools import find_packages, setup


setup(
    name="git-inversion",
    version="0.1.0",
    description="Search GitHub for ecosystem gaps, hype, and undervalued repos.",
    package_dir={"": "src"},
    packages=find_packages(where="src"),
    include_package_data=True,
    install_requires=["requests>=2.32.0"],
)
