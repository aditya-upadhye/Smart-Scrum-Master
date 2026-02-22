import { Component, OnInit, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatIconModule } from '@angular/material/icon';
import { MatTooltipModule } from '@angular/material/tooltip';
import { ConnectivityService, ConnectionStatus } from '../services/connectivity.service';
import { Subscription } from 'rxjs';

@Component({
  selector: 'app-connectivity-indicator',
  standalone: true,
  imports: [CommonModule, MatIconModule, MatTooltipModule],
  templateUrl: './connectivity-indicator.component.html',
  styleUrl: './connectivity-indicator.component.scss'
})
export class ConnectivityIndicatorComponent implements OnInit, OnDestroy {
  isOnline = false;
  jiraStatus: ConnectionStatus = ConnectionStatus.CHECKING;
  ConnectionStatus = ConnectionStatus; // Expose enum to template

  private subscriptions: Subscription[] = [];

  constructor(private connectivityService: ConnectivityService) {}

  ngOnInit(): void {
    // Subscribe to online status
    const onlineSub = this.connectivityService.isOnline$.subscribe(
      (isOnline) => {
        this.isOnline = isOnline;
      }
    );
    this.subscriptions.push(onlineSub);

    // Subscribe to JIRA status
    const jiraSub = this.connectivityService.jiraStatus$.subscribe(
      (status) => {
        this.jiraStatus = status;
      }
    );
    this.subscriptions.push(jiraSub);
  }

  ngOnDestroy(): void {
    // Clean up subscriptions
    this.subscriptions.forEach(sub => sub.unsubscribe());
  }

  /**
   * Get the tooltip text based on current connectivity status
   */
  getTooltipText(): string {
    if (!this.isOnline) {
      return 'Offline - No internet connection';
    }

    switch (this.jiraStatus) {
      case ConnectionStatus.CONNECTED:
        return 'Online - JIRA connected';
      case ConnectionStatus.DISCONNECTED:
        return 'Online - JIRA disconnected';
      case ConnectionStatus.CHECKING:
        return 'Checking JIRA connection...';
      case ConnectionStatus.ERROR:
        return 'Online - JIRA connection error';
      default:
        return 'Unknown status';
    }
  }

  /**
   * Get the indicator color class based on status
   */
  getIndicatorClass(): string {
    if (!this.isOnline) {
      return 'offline';
    }

    switch (this.jiraStatus) {
      case ConnectionStatus.CONNECTED:
        return 'online';
      case ConnectionStatus.DISCONNECTED:
      case ConnectionStatus.ERROR:
        return 'error';
      case ConnectionStatus.CHECKING:
        return 'checking';
      default:
        return 'offline';
    }
  }

  /**
   * Get the icon name based on status
   */
  getIconName(): string {
    if (!this.isOnline) {
      return 'cloud_off';
    }

    switch (this.jiraStatus) {
      case ConnectionStatus.CONNECTED:
        return 'cloud_done';
      case ConnectionStatus.DISCONNECTED:
      case ConnectionStatus.ERROR:
        return 'cloud_off';
      case ConnectionStatus.CHECKING:
        return 'cloud_sync';
      default:
        return 'cloud_off';
    }
  }
}
