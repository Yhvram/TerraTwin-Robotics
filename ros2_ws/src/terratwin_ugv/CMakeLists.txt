cmake_minimum_required(VERSION 3.8)
project(terratwin_ugv)

find_package(ament_cmake REQUIRED)

install(
  DIRECTORY urdf launch config
  DESTINATION share/${PROJECT_NAME}
)

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_urdf test/test_urdf.py)
  ament_add_pytest_test(test_controllers test/test_controllers.py)
  ament_add_pytest_test(test_sensors test/test_sensors.py)
endif()

ament_package()
