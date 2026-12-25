# Robot handshake design

Only vision status and the passive fake robot observer are implemented. The bridge heartbeat indicates bridge activity. It cannot establish that inference is healthy or that a robot is connected.

When hardware is available, the laptop will advance /vision/status heartbeat every 100 ms and the robot will increment /robot/heartbeat (std_msgs/UInt64) each control loop. Each peer records counter changes using its own monotonic clock. Repeated values never extend the deadline. Never compare timestamps across machines.

Start in WAITING. Require three consecutive changes from the partner within the 500 ms timeout between changes to enter CONNECTED. After 500 ms without change enter STALE, clear the streak and return to WAITING. A new session_id resets the streak. Reject incompatible protocol_version values. DDS liveliness and deadline indicators are supplementary.

Keep preview and inference running in WAITING and STALE. Gate the detection list before publishing both detection formats in the bridge, send empty arrays and show “Waiting for robot...” in the UI. The robot must ignore detections while the laptop counter is frozen. Tie future heartbeat advancement to application health so a stalled producer cannot look healthy. Compute latency_ms on the vision host only.
