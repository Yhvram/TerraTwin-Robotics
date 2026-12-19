cmake_minimum_required(VERSION 3.8)
project(terratwin_simulation)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY worlds launch config
  DESTINATION share/${PROJECT_NAME}
)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_world test/test_world.py)
  ament_add_pytest_test(test_launch test/test_launch.py)
  ament_add_pytest_test(test_bridge test/test_bridge.py)
endif()

ament_package()
