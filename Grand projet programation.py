import sys
import math
import random

from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QListWidget, QPushButton, QLabel, QMessageBox, QGraphicsView, QGraphicsScene, QFrame)
from PySide6.QtGui import QBrush, QPen, QPainter, QPolygonF
from PySide6.QtCore import Qt, QTimer, QPointF


#constantes

RADAR_RADIUS_KM = 70.0

LANDING_DURATION = 5.0          # durée atterrissage
LANDED_KEEP_TIME = 2.0          # temps d'affichage après l'atterrissage
RUNWAY_MIN_DELAY = 15.0         # délai entre deux avions sur la même piste

CONFLICT_TIME_HORIZON = 30.0  
CONFLICT_HORIZONTAL_MIN_KM = 3.0
CONFLICT_VERTICAL_MIN_FT = 1000.0

# seuils de collision
COLLISION_HORIZONTAL_KM = 1.0
COLLISION_VERTICAL_FT = 300.0
CRASH_KEEP_TIME = 3.0          


# classe avion
class Airplane:
    next_id = 1  

    def __init__(self, callsign, x, y, altitude, speed, heading):
        self.id = Airplane.next_id
        Airplane.next_id += 1

        # infos de base
        self.callsign = callsign      # nom du vol
        self.x = x                    # position en "km"
        self.y = y
        self.altitude = altitude      # ft
        self.speed = speed            # km/h
        self.heading = heading        # degrés
        self.fuel = 100.0             # %

        # EN_ROUTE / LANDING / LANDED / EMERGENCY / CRASHED
        self.status = "EN_ROUTE"

        # animation pour l'atterrissage 
        self.target_x = None
        self.target_y = None
        self.runway_index = None   

        self.landing_start_x = None
        self.landing_start_y = None
        self.landing_start_altitude = None
        self.landing_progress = 0.0 

        # temps passé après atterrissage
        self.landed_time = 0.0
        # temps passé après crash
        self.crashed_time = 0.0

    def update(self, dt_seconds):
        # avion déjà posé -> on le laisse sur la piste un peu
        if self.status == "LANDED":
            self.landed_time += dt_seconds
            return

        # avion déjà crashé -> on le laisse affiché un peu
        if self.status == "CRASHED":
            self.crashed_time += dt_seconds
            return

        # consommation
        self.fuel -= 0.01 * dt_seconds
        if self.fuel < 0:
            self.fuel = 0

        if self.fuel == 0 and self.status not in ("LANDING", "LANDED"):
            self.status = "EMERGENCY"

        # vol normal ou atterrissage
        if self.status == "LANDING" and self.target_x is not None:
            self._update_landing(dt_seconds)
        else:
            self._update_normal_flight(dt_seconds)

    def _update_normal_flight(self, dt_seconds):
        v = self.speed / 3600.0  # km/s
        angle_rad = math.radians(self.heading)
        self.x += v * math.cos(angle_rad) * dt_seconds
        self.y += v * math.sin(angle_rad) * dt_seconds

    def _update_landing(self, dt_seconds):

        # Initialisation (début atterissage)
        if self.landing_start_x is None:
            self.landing_start_x = self.x
            self.landing_start_y = self.y
            self.landing_start_altitude = self.altitude
            self.landing_progress = 0.0

        # progression de 0 à 1
        self.landing_progress += dt_seconds / LANDING_DURATION
        if self.landing_progress > 1.0:
            self.landing_progress = 1.0

        t = self.landing_progress

        self.x = self.landing_start_x + (self.target_x - self.landing_start_x) * t
        self.y = self.landing_start_y + (self.target_y - self.landing_start_y) * t

        # vecteur vers la piste
        dx_target = self.target_x - self.x
        dy_target = self.target_y - self.y
        dist_target = math.hypot(dx_target, dy_target)

        # on pointe le triangle vers la piste ( ça marche pas :/ )
        if dist_target > 1e-6:
            angle_rad = math.atan2(dy_target, dx_target)
            angle_deg = math.degrees(angle_rad)
            self.heading = (angle_deg + 180) % 360

        # altitude qui descend 
        self.altitude = self.landing_start_altitude * (1.0 - t)
        if self.altitude < 0:
            self.altitude = 0

        # fin de l'atterrissage
        if self.landing_progress >= 1.0:
            self.status = "LANDED"
            self.landed_time = 0.0


#SIMU

class Simulation:
    def __init__(self):
        self.airplanes = []
        self.time = 0.0
        self.radius_km = RADAR_RADIUS_KM

        # pistes
        self.runway_count = 3
        self.runway_cooldowns = [0.0, 0.0, 0.0]
        self.runway_min_delay = RUNWAY_MIN_DELAY

        # positions des pistes (en bas du radar)
        y_piste = -45
        self.runway_positions = [
            (-18, y_piste),
            (0,  y_piste),
            (18, y_piste),
        ]

    # gestion avions

    def add_random_airplane(self):
        heading = random.uniform(0, 360)
        angle = math.radians(heading + 180)

        x = self.radius_km * math.cos(angle)
        y = self.radius_km * math.sin(angle)

        callsign = "AF" + str(random.randint(100, 999))
        speed = random.uniform(350, 550)
        altitude = random.choice([3000, 5000, 8000, 10000])

        plane = Airplane(callsign, x, y, altitude, speed, heading)
        self.airplanes.append(plane)

    def remove_finished_airplanes(self):
        new_list = []
        for p in self.airplanes:
            if p.status == "LANDED" and p.landed_time > LANDED_KEEP_TIME:
                continue
            if p.status == "CRASHED" and p.crashed_time > CRASH_KEEP_TIME:
                continue
            new_list.append(p)
        self.airplanes = new_list

    # gestion pistes

    def can_land_on_runway(self, runway_index):
        return self.runway_cooldowns[runway_index] <= 0

    def ask_landing(self, plane, runway_index):
        if plane is None:
            return False
        if not self.can_land_on_runway(runway_index):
            return False

        plane.status = "LANDING"
        plane.target_x, plane.target_y = self.runway_positions[runway_index]
        plane.runway_index = runway_index

        plane.landing_start_x = None
        plane.landing_start_y = None
        plane.landing_start_altitude = None
        plane.landing_progress = 0.0
        plane.landed_time = 0.0

        self.runway_cooldowns[runway_index] = self.runway_min_delay
        return True

    # detection collisions

    def handle_collisions(self):
        n = len(self.airplanes)
        for i in range(n):
            p1 = self.airplanes[i]
            for j in range(i + 1, n):
                p2 = self.airplanes[j]

                # si l'un est déjà posé ou crashé, on ignore pour le crash
                if p1.status in ("LANDED", "CRASHED") or p2.status in ("LANDED", "CRASHED"):
                    continue

                d_now = math.hypot(p1.x - p2.x, p1.y - p2.y)
                alt_diff = abs(p1.altitude - p2.altitude)

                if d_now < COLLISION_HORIZONTAL_KM and alt_diff < COLLISION_VERTICAL_FT:
                    # collision
                    p1.status = "CRASHED"
                    p2.status = "CRASHED"
                    p1.crashed_time = 0.0
                    p2.crashed_time = 0.0

    # MAJ global

    def update(self, dt_seconds):
        self.time += dt_seconds

        # maj des avions
        for plane in self.airplanes:
            plane.update(dt_seconds)

        #collisions
        self.handle_collisions()

        # suppression des avions
        self.remove_finished_airplanes()

        # mise à jour des cooldowns pistes
        for i in range(self.runway_count):
            if self.runway_cooldowns[i] > 0:
                self.runway_cooldowns[i] -= dt_seconds
                if self.runway_cooldowns[i] < 0:
                    self.runway_cooldowns[i] = 0

    # detection si jamais y'a un conflit

    def _future_position(self, plane, t):
        v = plane.speed / 3600.0
        angle = math.radians(plane.heading)
        fx = plane.x + v * math.cos(angle) * t
        fy = plane.y + v * math.sin(angle) * t
        return fx, fy

    def get_conflict_plane_ids(self):

        conflict_ids = set()
        n = len(self.airplanes)

        for i in range(n):
            p1 = self.airplanes[i]
            for j in range(i + 1, n):
                p2 = self.airplanes[j]

                if p1.status == "LANDING" or p2.status == "LANDING":
                    continue
                if p1.status == "CRASHED" or p2.status == "CRASHED":
                    continue

                d_now = math.hypot(p1.x - p2.x, p1.y - p2.y)
                alt_diff = abs(p1.altitude - p2.altitude)

                f1x, f1y = self._future_position(p1, CONFLICT_TIME_HORIZON)
                f2x, f2y = self._future_position(p2, CONFLICT_TIME_HORIZON)
                d_future = math.hypot(f1x - f2x, f1y - f2y)

                if (d_now < CONFLICT_HORIZONTAL_MIN_KM or d_future < CONFLICT_HORIZONTAL_MIN_KM) \
                        and alt_diff < CONFLICT_VERTICAL_MIN_FT:
                    conflict_ids.add(p1.id)
                    conflict_ids.add(p2.id)

        return conflict_ids

    def get_conflict_advice_for_plane(self, plane):
        if plane is None:
            return None, ""

        best_other = None
        best_dist = None

        for other in self.airplanes:
            if other is plane:
                continue

            d_now = math.hypot(plane.x - other.x, plane.y - other.y)
            alt_diff = abs(plane.altitude - other.altitude)

            f1x, f1y = self._future_position(plane, CONFLICT_TIME_HORIZON)
            f2x, f2y = self._future_position(other, CONFLICT_TIME_HORIZON)
            d_future = math.hypot(f1x - f2x, f1y - f2y)

            if (d_now < CONFLICT_HORIZONTAL_MIN_KM or d_future < CONFLICT_HORIZONTAL_MIN_KM) \
                    and alt_diff < CONFLICT_VERTICAL_MIN_FT:

                crit = min(d_now, d_future)
                if best_dist is None or crit < best_dist:
                    best_dist = crit
                    best_other = other

        if best_other is None:
            return None, ""

        if plane.altitude <= best_other.altitude:
            advice = "MONTER cet avion pour éviter la rencontre."
        else:
            advice = "DESCENDRE cet avion pour éviter la rencontre."

        return best_other, advice


# partie graphique (gauche)

class RadarView(QGraphicsView):
    def __init__(self, simulation, parent=None):
        super().__init__(parent)
        self.simulation = simulation

        self.scene = QGraphicsScene(self)
        self.setScene(self.scene)

        r = self.simulation.radius_km
        self.scene.setSceneRect(-r, -r, 2 * r, 2 * r)

        self.setRenderHint(QPainter.Antialiasing, True)
        self.setMinimumSize(750, 750)  # grande zone pour bien voir

    def redraw(self, selected_plane=None, conflict_ids=None):
        if conflict_ids is None:
            conflict_ids = set()

        self.scene.clear()
        r = self.simulation.radius_km

        # cercle principal du radar
        self.scene.addEllipse(-r, -r, 2 * r, 2 * r, QPen(Qt.cyan))

        # visu des pistes
        for i in range(self.simulation.runway_count):
            x, y = self.simulation.runway_positions[i]
            width = 10
            height = 5
            rect = self.scene.addRect(
                x - width / 2,
                y - height / 2,
                width,
                height,
                QPen(Qt.white),
                QBrush(Qt.darkGray)
            )
            if self.simulation.runway_cooldowns[i] > 0:
                rect.setBrush(QBrush(Qt.red))

        # visu des avions 
        for plane in self.simulation.airplanes:
            # couleur en fonction de l'état / conflit
            if plane.status == "CRASHED":
                color = Qt.darkRed
            elif plane.id in conflict_ids:
                color = Qt.magenta
            elif plane.status == "LANDING":
                color = Qt.green
            elif plane.status == "EMERGENCY":
                color = Qt.red
            else:
                color = Qt.yellow

            # petit cercle
            radius = 1.4
            circle = self.scene.addEllipse(
                plane.x - radius,
                plane.y - radius,
                2 * radius,
                2 * radius,
                QPen(Qt.black),
                QBrush(color)
            )

            # le triangle
            triangle = QPolygonF([
                QPointF(6, 0),    # nez
                QPointF(-3, -2),  # arrière haut
                QPointF(-3, 2)    # arrière bas
            ])
            arrow = self.scene.addPolygon(triangle, QPen(Qt.black), QBrush(color))
            arrow.setPos(plane.x, plane.y)
            arrow.setRotation(-plane.heading - 90)  # on tourne par rapport au cap

            if selected_plane is not None and plane.id == selected_plane.id:
                circle.setPen(QPen(Qt.white, 2))

        self.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)


# Fenetre principale

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("Contrôle aérien - Projet Python")
        self.resize(1300, 700)

        self.simulation = Simulation()
        for _ in range(4):
            self.simulation.add_random_airplane()

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout()
        central.setLayout(main_layout)

        # le radar
        self.radar_view = RadarView(self.simulation)
        main_layout.addWidget(self.radar_view, stretch=3)

        # le panneau droit
        right_panel = QVBoxLayout()
        main_layout.addLayout(right_panel, stretch=2)

        title = QLabel("Panneau de contrôle")
        title.setStyleSheet("font-weight: bold; font-size: 18px;")
        right_panel.addWidget(title)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        right_panel.addWidget(line)

        right_panel.addWidget(QLabel("Avions dans la zone :"))
        self.list_widget = QListWidget()
        right_panel.addWidget(self.list_widget)

        self.info_label = QLabel("Sélectionnez un avion pour voir les détails.")
        self.info_label.setWordWrap(True)
        right_panel.addWidget(self.info_label)

        self.conflict_label = QLabel("")
        self.conflict_label.setWordWrap(True)
        self.conflict_label.setStyleSheet("color: red;")
        right_panel.addWidget(self.conflict_label)

        right_panel.addWidget(QLabel("Commandes d'altitude et de cap :"))
        controls_layout = QHBoxLayout()
        right_panel.addLayout(controls_layout)

        self.btn_left = QPushButton("← Gauche")
        self.btn_right = QPushButton("Droite →")
        self.btn_up = QPushButton("Monter +500 ft")
        self.btn_down = QPushButton("Descendre -500 ft")

        controls_layout.addWidget(self.btn_left)
        controls_layout.addWidget(self.btn_right)
        controls_layout.addWidget(self.btn_up)
        controls_layout.addWidget(self.btn_down)

        runway_title = QLabel("Pistes d'atterrissage (délai 15 s) :")
        runway_title.setStyleSheet("font-weight: bold;")
        right_panel.addWidget(runway_title)

        self.runway_labels = []
        self.runway_buttons = []

        for i in range(self.simulation.runway_count):
            hl = QHBoxLayout()
            lbl = QLabel(f"Piste {i+1} :")
            btn = QPushButton(f"Atterrir piste {i+1}")
            hl.addWidget(lbl)
            hl.addWidget(btn)
            right_panel.addLayout(hl)

            self.runway_labels.append(lbl)
            self.runway_buttons.append(btn)

        self.btn_add_plane = QPushButton("Ajouter un avion dans la zone")
        right_panel.addWidget(self.btn_add_plane)

        right_panel.addStretch()

        # les connexions
        self.list_widget.currentRowChanged.connect(self.on_selection_changed)
        self.btn_left.clicked.connect(self.turn_left)
        self.btn_right.clicked.connect(self.turn_right)
        self.btn_up.clicked.connect(self.altitude_up)
        self.btn_down.clicked.connect(self.altitude_down)
        self.btn_add_plane.clicked.connect(self.add_plane)

        for i, btn in enumerate(self.runway_buttons):
            btn.clicked.connect(lambda checked, idx=i: self.order_landing(idx))

        self.refresh_airplane_list()
        self.update_runway_labels()

        # les timer
        self.timer = QTimer(self)
        self.timer.setInterval(50)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

        conflict_ids = self.simulation.get_conflict_plane_ids()
        self.radar_view.redraw(self.get_selected_plane(), conflict_ids)

    def get_selected_plane(self):
        row = self.list_widget.currentRow()
        if row < 0 or row >= len(self.simulation.airplanes):
            return None
        return self.simulation.airplanes[row]

    def refresh_airplane_list(self):
        """Met à jour la liste SANS perdre la sélection."""
        selected_plane = self.get_selected_plane()
        selected_id = selected_plane.id if selected_plane else None

        self.list_widget.blockSignals(True)
        self.list_widget.clear()
        for plane in self.simulation.airplanes:
            text = (
                f"{plane.callsign} | Alt: {int(plane.altitude)} ft | "
                f"V: {int(plane.speed)} km/h | Cap: {int(plane.heading)}° | "
                f"Statut: {plane.status}"
            )
            self.list_widget.addItem(text)

        if selected_id is not None:
            for i, plane in enumerate(self.simulation.airplanes):
                if plane.id == selected_id:
                    self.list_widget.setCurrentRow(i)
                    break
        self.list_widget.blockSignals(False)

    def update_info_panel(self):
        plane = self.get_selected_plane()
        if plane is None:
            self.info_label.setText("Sélectionnez un avion pour voir les détails.")
            self.conflict_label.setText("")
            return

        txt = (
            f"Vol : {plane.callsign}\n"
            f"Position : ({plane.x:.1f} km ; {plane.y:.1f} km)\n"
            f"Altitude : {plane.altitude:.0f} ft\n"
            f"Vitesse : {plane.speed:.0f} km/h\n"
            f"Cap : {plane.heading:.0f}°\n"
            f"Carburant : {plane.fuel:.1f} %\n"
            f"Statut : {plane.status}"
        )
        self.info_label.setText(txt)

        other, advice = self.simulation.get_conflict_advice_for_plane(plane)
        if other is not None:
            self.conflict_label.setText( f"⚠ Risque de rencontre avec {other.callsign}.\nConseil : {advice}")
        else:
            self.conflict_label.setText("")

    def update_runway_labels(self):
        for i in range(self.simulation.runway_count):
            cd = self.simulation.runway_cooldowns[i]
            if cd <= 0:
                text = f"Piste {i+1} : LIBRE"
                self.runway_labels[i].setStyleSheet("color: green;")
                self.runway_buttons[i].setEnabled(True)
            else:
                text = f"Piste {i+1} : OCCUPÉE (encore {cd:4.1f} s)"
                self.runway_labels[i].setStyleSheet("color: red;")
                self.runway_buttons[i].setEnabled(False)
            self.runway_labels[i].setText(text)


    def on_selection_changed(self, _index):
        self.update_info_panel()
        conflict_ids = self.simulation.get_conflict_plane_ids()
        self.radar_view.redraw(self.get_selected_plane(), conflict_ids)

    def add_plane(self):
        self.simulation.add_random_airplane()
        self.refresh_airplane_list()
        self.update_info_panel()

    def turn_left(self):
        plane = self.get_selected_plane()
        if plane is not None:
            plane.heading = (plane.heading - 10) % 360
            self.refresh_airplane_list()
            self.update_info_panel()

    def turn_right(self):
        plane = self.get_selected_plane()
        if plane is not None:
            plane.heading = (plane.heading + 10) % 360
            self.refresh_airplane_list()
            self.update_info_panel()

    def altitude_up(self):
        plane = self.get_selected_plane()
        if plane is not None:
            plane.altitude += 500
            self.refresh_airplane_list()
            self.update_info_panel()

    def altitude_down(self):
        plane = self.get_selected_plane()
        if plane is not None:
            plane.altitude -= 500
            if plane.altitude < 0:
                plane.altitude = 0
            self.refresh_airplane_list()
            self.update_info_panel()

    def order_landing(self, runway_index):
        plane = self.get_selected_plane()
        if plane is None:
            return

        ok = self.simulation.ask_landing(plane, runway_index)
        if not ok:
            QMessageBox.warning( self, "Piste occupée", "On ne peut pas utiliser deux fois la même piste en moins de 15 secondes.")
        else:
            QMessageBox.information(self, "Atterrissage", f"{plane.callsign} commence son atterrissage sur la piste {runway_index+1}.")
        self.refresh_airplane_list()
        self.update_info_panel()
        self.update_runway_labels()

    # boucle simu
    def tick(self):
        self.simulation.update(0.05)
        self.refresh_airplane_list()
        self.update_info_panel()
        self.update_runway_labels()

        conflict_ids = self.simulation.get_conflict_plane_ids()
        self.radar_view.redraw(self.get_selected_plane(), conflict_ids)


def main():
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
