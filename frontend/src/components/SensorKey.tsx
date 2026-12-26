import { useToast } from './toast'
import { Button, Modal } from './ui'

export type NewKey = { id: number; key: string; kind?: string }

/** The settings file for the ESP32. The key is shown one time, later only a new one can be made. */
export function SensorKey({ sensor, onClose }: { sensor: NewKey; onClose: () => void }) {
  const toast = useToast()
  const file = `SENSOR_ID = ${sensor.id}
SENSOR_KIND = "${sensor.kind}"
SENSOR_KEY = "${sensor.key}"

WIFI_NAME = ""
WIFI_PASSWORD = ""
BROKER = "192.168.1.20"  # the computer with CivicTrack
BROKER_PASSWORD = ""  # MQTT_DEVICE_PASSWORD from .env
`
  return (
    <Modal title="Settings for the device" onClose={onClose}>
      <div className="space-y-4">
        <p>
          Save this as <code className="font-mono">settings.py</code> on the ESP32 next to the files
          from <code className="font-mono">iot/esp32</code>. The key is shown only now.
        </p>
        <pre className="overflow-x-auto rounded-control bg-hover p-4 font-mono text-[13px]">
          {file}
        </pre>
        <div className="flex justify-end gap-2">
          <Button
            variant="secondary"
            onClick={() =>
              navigator.clipboard.writeText(file).then(() => toast.success('Copied.'), toast.error)
            }
          >
            Copy
          </Button>
          <Button onClick={onClose}>Done</Button>
        </div>
      </div>
    </Modal>
  )
}
