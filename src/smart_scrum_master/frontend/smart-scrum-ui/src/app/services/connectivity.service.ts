import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { BehaviorSubject, Observable, interval } from 'rxjs';

export enum ConnectionStatus {
  CONNECTED = 'connected',
  DISCONNECTED = 'disconnected',
  CHECKING = 'checking',
  ERROR = 'error'
}

@Injectable({
  providedIn: 'root'
})
export class ConnectivityService {
  private readonly API_BASE_URL = 'http://localhost:8000';
  private readonly CHECK_INTERVAL = 30000; // 30 seconds

  // BehaviorSubjects for online status and JIRA status
  private isOnlineSubject = new BehaviorSubject<boolean>(navigator.onLine);
  private jiraStatusSubject = new BehaviorSubject<ConnectionStatus>(ConnectionStatus.CHECKING);

  // Public observables
  public isOnline$: Observable<boolean> = this.isOnlineSubject.asObservable();
  public jiraStatus$: Observable<ConnectionStatus> = this.jiraStatusSubject.asObservable();

  private connectivityCheckInterval: any;
  private connectivityChangeCallbacks: Array<(isOnline: boolean) => void> = [];

  constructor(private http: HttpClient) {
    this.setupEventListeners();
    this.startPeriodicChecks();
    // Initial connectivity check
    this.checkConnectivity();
    this.checkJiraConnectivity();
  }

  /**
   * Set up event listeners for online/offline events
   */
  private setupEventListeners(): void {
    window.addEventListener('online', () => this.handleOnlineEvent());
    window.addEventListener('offline', () => this.handleOfflineEvent());
  }

  /**
   * Handle online event
   */
  private handleOnlineEvent(): void {
    this.isOnlineSubject.next(true);
    this.checkJiraConnectivity();
    this.triggerConnectivityCallbacks(true);
  }

  /**
   * Handle offline event
   */
  private handleOfflineEvent(): void {
    this.isOnlineSubject.next(false);
    this.jiraStatusSubject.next(ConnectionStatus.DISCONNECTED);
    this.triggerConnectivityCallbacks(false);
  }

  /**
   * Trigger all registered connectivity change callbacks
   */
  private triggerConnectivityCallbacks(isOnline: boolean): void {
    this.connectivityChangeCallbacks.forEach(callback => {
      try {
        callback(isOnline);
      } catch (error) {
        console.error('Error in connectivity callback:', error);
      }
    });
  }

  /**
   * Start periodic connectivity checks
   */
  private startPeriodicChecks(): void {
    this.connectivityCheckInterval = interval(this.CHECK_INTERVAL).subscribe(() => {
      this.checkConnectivity();
      if (this.isOnlineSubject.value) {
        this.checkJiraConnectivity();
      }
    });
  }

  /**
   * Check basic connectivity using navigator.onLine
   */
  public async checkConnectivity(): Promise<boolean> {
    const isOnline = navigator.onLine;
    this.isOnlineSubject.next(isOnline);
    return isOnline;
  }

  /**
   * Check JIRA connectivity by calling /credentials/test endpoint
   */
  public async checkJiraConnectivity(): Promise<boolean> {
    if (!this.isOnlineSubject.value) {
      this.jiraStatusSubject.next(ConnectionStatus.DISCONNECTED);
      return false;
    }

    this.jiraStatusSubject.next(ConnectionStatus.CHECKING);

    try {
      const response = await this.http.post<{ isConnected: boolean; message: string }>(
        `${this.API_BASE_URL}/credentials/test`,
        {}
      ).toPromise();

      if (response?.isConnected) {
        this.jiraStatusSubject.next(ConnectionStatus.CONNECTED);
        return true;
      } else {
        this.jiraStatusSubject.next(ConnectionStatus.ERROR);
        return false;
      }
    } catch (error) {
      console.error('JIRA connectivity check failed:', error);
      this.jiraStatusSubject.next(ConnectionStatus.ERROR);
      return false;
    }
  }

  /**
   * Register a callback for connectivity changes
   */
  public onConnectivityChange(callback: (isOnline: boolean) => void): void {
    this.connectivityChangeCallbacks.push(callback);
  }

  /**
   * Unregister a callback for connectivity changes
   */
  public removeConnectivityCallback(callback: (isOnline: boolean) => void): void {
    const index = this.connectivityChangeCallbacks.indexOf(callback);
    if (index > -1) {
      this.connectivityChangeCallbacks.splice(index, 1);
    }
  }

  /**
   * Get current online status
   */
  public get isOnline(): boolean {
    return this.isOnlineSubject.value;
  }

  /**
   * Get current JIRA status
   */
  public get jiraStatus(): ConnectionStatus {
    return this.jiraStatusSubject.value;
  }

  /**
   * Clean up resources
   */
  public ngOnDestroy(): void {
    if (this.connectivityCheckInterval) {
      this.connectivityCheckInterval.unsubscribe();
    }
    window.removeEventListener('online', () => this.handleOnlineEvent());
    window.removeEventListener('offline', () => this.handleOfflineEvent());
  }
}
