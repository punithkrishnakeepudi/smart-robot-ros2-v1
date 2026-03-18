from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QCheckBox, QScrollArea
from PyQt6.QtCore import Qt

class StatusWidget(QWidget):
    def __init__(self, node):
        super().__init__()
        self.node = node
        main_layout = QVBoxLayout(self)
        
        self.expected_nodes = list(self.node.pm.nodes_map.keys())
        self.toggle_switches = {}
        self.error_labels = {}
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QFrame()
        container.setStyleSheet("""
            QFrame {
                background-color: #333;
                border-radius: 8px;
            }
            QCheckBox {
                spacing: 10px;
                font-size: 14px;
            }
            QCheckBox::indicator {
                width: 40px;
                height: 20px;
                border-radius: 10px;
            }
            QCheckBox::indicator:unchecked {
                background-color: #ff4444;
            }
            QCheckBox::indicator:checked {
                background-color: #00C851;
            }
        """)
        v_layout = QVBoxLayout(container)
        
        # Add headers
        header_layout = QHBoxLayout()
        header_name = QLabel("<b>Node Name / Toggle ON</b>")
        header_status = QLabel("<b>Error Traceback</b>")
        header_layout.addWidget(header_name, 1)
        header_layout.addWidget(header_status, 2)
        v_layout.addLayout(header_layout)
        
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        v_layout.addWidget(line)
        
        for n_name in self.expected_nodes:
            row_layout = QHBoxLayout()
            
            toggle = QCheckBox(n_name)
            toggle.setChecked(True) # Started automatically
            toggle.stateChanged.connect(lambda state, n=n_name: self.handle_toggle(n, state))
            
            error_lbl = QLabel("")
            error_lbl.setStyleSheet("color: #ffaa00; font-size: 11px;")
            error_lbl.setWordWrap(True)
            
            row_layout.addWidget(toggle, 1)
            row_layout.addWidget(error_lbl, 2)
            
            v_layout.addLayout(row_layout)
            self.toggle_switches[n_name] = toggle
            self.error_labels[n_name] = error_lbl
            
        v_layout.addStretch()
        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def handle_toggle(self, node_name, state):
        # PyQt6: stateChanged emits Qt.CheckState enum, not plain int
        if state == Qt.CheckState.Checked.value or state == Qt.CheckState.Checked:
            self.node.pm.start_node(node_name)
        else:
            self.node.pm.stop_node(node_name)

    def update_nodes(self, active_nodes, errors_dict):
        # We don't strictly setChecked based on ros2 nodes because Popen startup takes a sec, 
        # but we DO display any captured stderr errors!
        for n_name, toggle in self.toggle_switches.items():
            err_text = errors_dict.get(n_name, "")
            self.error_labels[n_name].setText(err_text)
