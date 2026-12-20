import Foundation
import Network

/// Принимает UDP-пакеты на 127.0.0.1:port. Слушает только loopback,
/// поэтому iOS не спрашивает разрешение на локальную сеть.
final class LocalUDPReceiver {
    private let port: UInt16
    private let queue: DispatchQueue
    private let onData: (Data) -> Void
    private var listener: NWListener?
    private var connections: [NWConnection] = []

    init(port: UInt16, queue: DispatchQueue, onData: @escaping (Data) -> Void) {
        self.port = port
        self.queue = queue
        self.onData = onData
    }

    func start() {
        queue.async { self.startListener() }
    }

    func stop() {
        queue.async {
            self.listener?.cancel()
            self.listener = nil
            self.connections.forEach { $0.cancel() }
            self.connections.removeAll()
        }
    }

    private func startListener() {
        listener?.cancel()
        let params = NWParameters.udp
        params.allowLocalEndpointReuse = true
        params.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback), port: NWEndpoint.Port(rawValue: port)!)
        guard let listener = try? NWListener(using: params) else {
            queue.asyncAfter(deadline: .now() + 1) { self.startListener() }
            return
        }
        listener.newConnectionHandler = { [weak self] connection in
            guard let self else { return }
            self.connections.append(connection)
            connection.stateUpdateHandler = { [weak self, weak connection] state in
                guard let self, let connection else { return }
                switch state {
                case .failed, .cancelled:
                    self.connections.removeAll { $0 === connection }
                default: break
                }
            }
            connection.start(queue: self.queue)
            self.receive(on: connection)
        }
        listener.stateUpdateHandler = { [weak self] state in
            guard let self else { return }
            if case .failed = state {
                self.queue.asyncAfter(deadline: .now() + 1) { self.startListener() }
            }
        }
        listener.start(queue: queue)
        self.listener = listener
    }

    private func receive(on connection: NWConnection) {
        connection.receiveMessage { [weak self] data, _, _, error in
            guard let self else { return }
            if let data, !data.isEmpty { self.onData(data) }
            if error == nil { self.receive(on: connection) }
        }
    }
}

/// Отправляет UDP-пакеты на 127.0.0.1:port. Если получателя ещё нет — пакет просто теряется.
final class LocalUDPSender {
    private let port: UInt16
    private let queue: DispatchQueue
    private var connection: NWConnection?

    init(port: UInt16, queue: DispatchQueue) {
        self.port = port
        self.queue = queue
    }

    func send(_ data: Data) {
        queue.async {
            let connection = self.liveConnection()
            connection.send(content: data, completion: .contentProcessed { _ in })
        }
    }

    private func liveConnection() -> NWConnection {
        if let connection {
            switch connection.state {
            case .failed, .cancelled: break
            default: return connection
            }
        }
        let connection = NWConnection(host: .ipv4(.loopback), port: NWEndpoint.Port(rawValue: port)!, using: .udp)
        connection.start(queue: queue)
        self.connection = connection
        return connection
    }
}
