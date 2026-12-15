# Versión mínima de CMake necesaria para este proyecto.
cmake_minimum_required(VERSION 3.20.0)

# Incorpora Zephyr y prepara la aplicación.
find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
# Da nombre al proyecto de aplicación.
project(sensor_aparcamiento_001_mvp)

# Compila el código de la aplicación.
target_sources(app PRIVATE src/main.c)
